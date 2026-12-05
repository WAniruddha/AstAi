"""Deterministic life overview projected from the single selected calculation."""

import calendar
from datetime import datetime, timezone
from uuid import UUID, uuid4
from typing import Literal
from zoneinfo import ZoneInfo

from astai import life_rules
from astai.career_guide import JobPending
from astai.career_rules import digest
from astai.chart_explorer import (
    ChartDiagram,
    PeriodRow,
    audited,
    available_vargas,
    diagrams,
    period_gaps,
    period_rows,
    restore_natal_markers,
    verified_natal_positions,
)
from astai.kp import KPTables, kp_tables
from astai.evidence import ChartSnapshot, PlacementEvidence, whole_sign_house_fact
from astai.guide_writer import EvidenceLine, Frozen, evidence_line, period_keys, planet_in_sentence, validate_sections
from astai.private_store import JobSpec, PrivateStore, ReportBody
from astai.presentation import NatalPosition
from astai.engine.constants import SIGNS
from astai.engine.vargas import SPEC_BY_CODE

KIND = "life-overview.v1"
TEMPLATE = "life-overview.en.v1.3"


class LifeChapter(Frozen):
    id: str
    title: str
    introduction: str
    reflection: str
    fact_ids: tuple[str, ...] = ()
    finding_ids: tuple[str, ...] = ()
    omission: str | None = None


class LifeDraft(Frozen):
    schema_version: Literal["life-draft.v1"] = "life-draft.v1"
    sections: tuple[LifeChapter, ...]


class LifeFinding(Frozen):
    key: str
    fact_id: str
    meaning: str
    limit: str
    predicate: str
    locator: str
    school: str
    tier: str
    technique: str
    direction: str
    reviewer: str
    review_record: str
    rule_digest: str


class LifeCheckpoint(Frozen):
    title: str
    reflection: str
    instant: datetime
    period: PeriodRow | None


class LifeRevision(Frozen):
    schema_version: Literal["life-report.v1"] = "life-report.v1"
    revision_id: str
    chart_id: str
    snapshot_id: str
    created_at: datetime
    as_of: datetime
    engine_version: str
    backend: str
    method_profile: str
    precision: str
    template: str = TEMPLATE
    mode: Literal["offline"] = "offline"
    validator: Literal["passed"] = "passed"
    rule_pack_hash: str
    draft: LifeDraft
    evidence: tuple[EvidenceLine, ...]
    findings: tuple[LifeFinding, ...]
    period_method: str | None
    year_days: float | None
    coverage_end: datetime | None
    checkpoints: tuple[LifeCheckpoint, ...]
    timeline: tuple[PeriodRow, ...]
    subperiods: tuple[PeriodRow, ...]
    diagrams: tuple[ChartDiagram, ...]
    natal_positions: tuple[NatalPosition, ...] = ()
    kp: KPTables | None = None
    omissions: tuple[str, ...]
    period_omissions: tuple[str, ...] = ()


def pack_hash():
    return digest(
        [
            (r.fingerprint, a.model_dump() if a and a.rule_digest == r.fingerprint else None)
            for r in life_rules.RULES
            for a in [life_rules.APPROVALS.get(r.key)]
        ]
    )


def chart_chapters(snapshot):
    chart = snapshot.chart
    houses = {h.house: (i, h) for i, h in enumerate(chart.whole_sign_houses)}
    evidence, findings, sections = {}, [], []
    available_houses = 0
    lens = {"learning": "D24", "work": "D10", "relationships": "D9", "home": "D4", "resources": "D2"}
    vargas = available_vargas(chart, snapshot.omissions)
    present = audited(chart, "SIDEREAL_STANDARD") and audited(chart, "ASTRONOMY_COMPUTED")
    for rule in life_rules.RULES:
        key = f"D1.H{rule.house}"
        approval = life_rules.APPROVALS.get(rule.key)
        fact_ids, finding_ids = (), ()
        row = houses.get(rule.house)
        if (
            not present
            or not row
            or row[1].sign not in SIGNS
            or any(k in snapshot.omissions for k in (key, "D1", "D1.houses"))
        ):
            omission = f"The audited Whole Sign record for house {rule.house} is unavailable."
        else:
            index, house = row
            fact = whole_sign_house_fact(
                house.sign,
                house.planets,
                "D1.whole_sign",
                [f"/whole_sign_houses/{index}"],
                "SIDEREAL_STANDARD",
            )
            available_houses += 1
            evidence[key] = evidence_line(key, fact)
            fact_ids = [key]
            details_missing = []
            for code in dict.fromkeys(("D1", lens.get(rule.domain, "D1"))):
                ref = f"{code}.{fact.value.lord}.placement"
                entry = vargas.get(code)
                if not audited(chart, "SHODASHAVARGA") or any(
                    k in snapshot.omissions for k in (ref, code, f"{code}.placements")
                ):
                    details_missing.append(code)
                    continue
                known = snapshot.facts.get(ref)
                if (
                    known
                    and known.status == "C"
                    and known.units == "placement"
                    and known.framework == f"{code}.whole_sign"
                    and known.audit_code == "SHODASHAVARGA"
                    and isinstance(known.value, PlacementEvidence)
                ):
                    evidence[ref] = evidence_line(ref, known)
                    fact_ids.append(ref)
                    continue
                if not entry:
                    details_missing.append(code)
                    continue
                vi, varga = entry
                placement = next(
                    ((j, p) for j, p in enumerate(varga.placements) if p.body == fact.value.lord), None
                )
                if placement is None:
                    details_missing.append(code)
                    continue
                j, planet = placement
                evidence[ref] = EvidenceLine(
                    key=ref,
                    value=f"{planet.sign}, house {planet.house}.",
                    method=varga.methodology,
                    framework=f"{code}.whole_sign",
                    audit_code="SHODASHAVARGA",
                    sources=(f"/shodashavarga/{vi}/placements/{j}",),
                )
                fact_ids.append(ref)
            if not approval or approval.rule_digest != rule.fingerprint:
                omission = f"The {rule.title.lower()} interpretation is awaiting domain review."
            elif rule.body not in house.planets:
                omission = f"The reviewed reading applies when {rule.body} occupies Whole Sign house {rule.house}. The cited house record does not list {rule.body}."
            else:
                omission = None
                finding_ids = (rule.key,)
                findings.append(
                    LifeFinding(
                        key=rule.key,
                        fact_id=key,
                        meaning=rule.reading,
                        limit=rule.limit,
                        predicate=f"{rule.body} in D1 H{rule.house}",
                        locator=rule.locator,
                        school=rule.school,
                        tier=rule.tier,
                        technique=rule.technique,
                        direction=rule.direction,
                        reviewer=approval.reviewer,
                        review_record=approval.record,
                        rule_digest=rule.fingerprint,
                    )
                )
            if details_missing:
                detail = f"House-lord placement unavailable in {', '.join(details_missing)}."
                omission = f"{omission} {detail}" if omission else detail
        introduction, reflection = rule.introduction, rule.reflection
        if rule.domain == "work":
            introduction = "Which responsibilities are worth taking on at work?"
            if key in fact_ids:
                label = planet_in_sentence(fact.value.lord)
                introduction += f" Your tenth house is in {house.sign}. Its ruler is {label}."
                career_ref = f"D10.{fact.value.lord}.placement"
                if career_ref in fact_ids:
                    introduction += f" In the career chart (D10), {label} is in {evidence[career_ref].value}"
            if not finding_ids:
                introduction += " This chapter has no reviewed finding that supports a change of role. Keep that decision open."
            reflection = ("For your next handoff, agree who will use the result and what they need it to do. "
                          "After delivery, ask whether it worked. Use that answer before accepting a larger version of the same responsibility.")
        sections.append(
            LifeChapter(
                id=rule.domain,
                title=rule.title,
                introduction=introduction,
                reflection=reflection,
                fact_ids=tuple(fact_ids),
                finding_ids=finding_ids,
                omission=omission,
            )
        )
    active = period_keys(snapshot) if audited(chart, "VIMSHOTTARI") else ()
    evidence.update({k: evidence_line(k, snapshot.facts[k]) for k in active})
    summary = (
        f"The chart supplies {available_houses} of eight Whole Sign house records for this overview. "
        "Use D1 to locate a house and D9 to compare a planet’s sign in the ninth division. "
        "The calendar shows the calculated periods for the selected date."
    )
    if "D1.H1" in evidence and "D1.H10" in evidence:
        summary += f" The first house opens in {houses[1][1].sign} and the tenth in {houses[10][1].sign}."
    if findings:
        summary += (
            " Reviewed readings appear in " + ", ".join(s.title for s in sections if s.finding_ids) + "."
        )
    else:
        summary += " The chapters pair the available calculations with reflection exercises. No reviewed interpretation matches."
    overview = LifeChapter(
        id="overview",
        title="Executive overview",
        introduction=summary,
        reflection="Start with the chapter closest to a question you already have. Record what fits your experience and what would change your view.",
        fact_ids=tuple(k for k in ("D1.H1", "D1.H10", *active) if k in evidence),
        finding_ids=tuple(f.key for f in findings),
    )
    return (overview, *sections), tuple(evidence.values()), tuple(findings)


def validate_life_draft(snapshot, draft, evidence, findings):
    """Bind supplied prose, citations and meanings to the selected chart and review record."""
    authorized, source_facts, allowed_findings = chart_chapters(snapshot)
    validate_sections(draft.sections, tuple((chapter,) for chapter in authorized))
    if evidence != source_facts or findings != allowed_findings:
        raise ValueError("Life evidence or interpretation differs from the selected calculation")

    fact_ids = {fact.key for fact in evidence}
    finding_ids = {finding.key for finding in findings}
    if fact_ids.intersection(snapshot.omissions):
        raise ValueError("An omitted life fact was cited")
    if {key for chapter in draft.sections for key in chapter.fact_ids} != fact_ids:
        raise ValueError("Life chapter evidence does not resolve")
    if {key for chapter in draft.sections for key in chapter.finding_ids} != finding_ids:
        raise ValueError("Life chapter interpretation does not resolve")

    rules = {rule.key: rule for rule in life_rules.RULES}
    for finding in findings:
        rule = rules[finding.key]
        approval = life_rules.APPROVALS.get(rule.key)
        chapter = next(ch for ch in draft.sections if ch.id == rule.domain)
        occupied = any(
            h.house == rule.house and rule.body in h.planets for h in snapshot.chart.whole_sign_houses
        )
        if (
            not occupied
            or not approval
            or approval.rule_digest != rule.fingerprint
            or finding.rule_digest != approval.rule_digest
            or finding.meaning != rule.reading
            or finding.limit != rule.limit
            or finding.key not in chapter.finding_ids
            or finding.fact_id != f"D1.H{rule.house}"
            or finding.fact_id not in chapter.fact_ids
        ):
            raise ValueError("Life interpretation requires its reviewed meaning and matching house")
    if any(not ch.finding_ids and not ch.omission for ch in draft.sections[1:]):
        raise ValueError("Missing life interpretation needs a chapter omission")


def generate_life(snapshot: ChartSnapshot) -> LifeRevision:
    chart = snapshot.chart
    sections, evidence, findings = chart_chapters(snapshot)
    draft = LifeDraft(sections=sections)
    validate_life_draft(snapshot, draft, evidence, findings)
    timing = audited(chart, "VIMSHOTTARI") and "vimshottari" not in snapshot.omissions
    majors = period_rows(chart, "MD") if timing else ()
    subs = tuple(child for md in majors for child in period_rows(chart, "AD", md))
    meta = chart.metadata
    birth = datetime.fromisoformat(meta.utc_datetime).astimezone(ZoneInfo(chart.input.timezone))
    instants = [
        (
            "At birth",
            birth,
            "The first visible interval begins at the recorded birth instant. Its balance can be shorter than a full major period.",
        ),
        (
            "Selected analysis instant",
            snapshot.as_of,
            "Use the running path in the overview to locate this reading within the major period.",
        ),
    ]
    prompts = {
        18: "Recall or imagine a learning project you chose for yourself. What help would make it possible to finish?",
        40: "Look across work, home and resources. Which commitment would you renegotiate if you were making it today?",
        65: "Choose an interest you might revisit with more time or different company. Describe the smallest way to begin.",
        80: "Consider what should remain accessible to you and to people you care about. Which skill, record or place would you choose to look after?",
    }
    for years, prompt in prompts.items():
        year = birth.year + years
        day = min(birth.day, calendar.monthrange(year, birth.month)[1])
        instants.append(
            (
                f"Calendar age {years}",
                birth.replace(year=year, day=day).astimezone(timezone.utc).astimezone(birth.tzinfo),
                prompt,
            )
        )
    horizon = chart.vimshottari.coverage_end
    checkpoints = []
    for label, instant, prompt in sorted(instants, key=lambda row: row[1]):
        md = (
            next((md for md in majors if md.contains(instant)), None)
            if horizon and instant < horizon
            else None
        )
        checkpoints.append(LifeCheckpoint(title=label, instant=instant, period=md, reflection=prompt))
    positions = verified_natal_positions(chart)
    available = diagrams(chart, snapshot.omissions, positions=positions)
    period_omissions = []
    if not majors:
        period_omissions.append("No audited major-period timeline is available.")
    if not any(k.startswith("vimshottari.") for k in sections[0].fact_ids):
        period_omissions.append("A complete running MD/AD/PD chain is unavailable at the analysis instant.")
    if horizon and majors:
        for start, end in period_gaps(majors, birth, horizon):
            period_omissions.append(
                f"Major-period coverage gap from {start.isoformat()} to {end.isoformat()} (exclusive)."
            )
        for major in majors:
            children = [p for p in subs if p.parents == (major.lord,) and major.start <= p.start < major.end]
            for start, end in period_gaps(children, major.start, min(major.end, horizon)):
                period_omissions.append(
                    f"{major.lord} subperiod coverage gap from {start.isoformat()} to {end.isoformat()} (exclusive)."
                )
    omissions = [s.omission for s in sections if s.omission] + period_omissions
    if len(available) < 16:
        omitted = [code for code in SPEC_BY_CODE if code not in {d.code for d in available}]
        omissions.append(f"Complete divisional placements are unavailable for {', '.join(omitted)}.")
    precision = chart.input.birth_time_uncertainty_seconds
    return LifeRevision(
        revision_id=uuid4().hex,
        chart_id=snapshot.chart_id,
        snapshot_id=snapshot.snapshot_id,
        created_at=datetime.now(timezone.utc),
        as_of=snapshot.as_of,
        engine_version=snapshot.engine_version,
        backend=meta.actual_ephemeris_backend,
        method_profile=f"{meta.zodiac} · {meta.ayanamsa} · Whole Sign · {meta.varga_profile}",
        precision="Birth-time uncertainty unspecified"
        if precision is None
        else f"Birth-time uncertainty ±{precision:g} seconds",
        rule_pack_hash=pack_hash(),
        draft=draft,
        evidence=evidence,
        findings=findings,
        period_method=chart.vimshottari.methodology if timing else None,
        year_days=chart.vimshottari.year_days if timing else None,
        coverage_end=horizon if timing else None,
        checkpoints=tuple(checkpoints),
        timeline=majors,
        subperiods=subs,
        diagrams=available,
        natal_positions=positions,
        kp=kp_tables(chart),
        omissions=tuple(omissions),
        period_omissions=tuple(period_omissions),
    )


def read_saved_life(store: PrivateStore, owner: str, run: str, report_id: str) -> LifeRevision:
    import json

    data = json.loads(store.export_report(owner, report_id, run))
    if data["versions"]["kind"] != KIND:
        raise LookupError("Life overview unavailable")
    report = LifeRevision.model_validate(data["body"]["sections"]["life"])
    if (report.revision_id, report.chart_id, report.snapshot_id) != (
        report_id,
        data["chart_id"],
        data["snapshot_id"],
    ):
        raise ValueError("Life revision identity conflict")
    missing_natal = "natal_positions" not in report.model_fields_set
    missing_kp = "kp" not in report.model_fields_set
    if missing_natal or missing_kp:
        snapshot = store.load(owner, run)
        if (snapshot.chart_id, snapshot.snapshot_id) == (report.chart_id, report.snapshot_id):
            if missing_natal:
                positions = verified_natal_positions(snapshot.chart)
                report = report.model_copy(update={
                    "diagrams": restore_natal_markers(report.diagrams, snapshot, positions), "natal_positions": positions,
                })
            if missing_kp:
                report = report.model_copy(update={"kp": kp_tables(snapshot.chart)})
    return report


def saved_life(
    store: PrivateStore,
    owner: str,
    run: str,
    *,
    generation_id: UUID | None = None,
    session_revision: LifeRevision | None = None,
) -> LifeRevision:
    snapshot = store.load(owner, run)
    spec = JobSpec(kind=KIND, model_version="offline", rule_version=pack_hash(), template_version=TEMPLATE)
    if session_revision:
        expected = generate_life(snapshot)
        # The store preserves UTC offsets, while ZoneInfo fold datetimes have different
        # equality semantics after deserialization. Compare the original wire values.
        generated = {"revision_id", "created_at"}
        if session_revision.model_dump(mode="json", exclude=generated) != expected.model_dump(
            mode="json", exclude=generated
        ):
            raise ValueError("Life revision differs from the selected chart and approved rule pack")
        generation_id = UUID(session_revision.revision_id)
    job = store.create_job(owner, run, spec, generation_id=generation_id)
    claim = store.claim(owner, job)
    if claim is None:
        report_id = store.completed_report(owner, job)
        if report_id:
            return read_saved_life(store, owner, run, report_id)
        raise JobPending("A life overview for this request is already being generated.")
    revision = session_revision or generate_life(snapshot)
    store.complete(
        owner,
        claim,
        ReportBody(sections={"life": revision.model_dump(mode="json")}),
        revision_id=UUID(revision.revision_id),
    )
    return revision
