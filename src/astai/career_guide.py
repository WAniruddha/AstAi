"""Build, validate and publish a revision against one trusted chart calculation."""
import asyncio
from dataclasses import replace
from datetime import datetime, timezone
from hashlib import sha256
import json
from time import monotonic
from uuid import UUID, uuid4

from astai.career_ledger import build_career_packet
from astai.kp import kp_tables
from astai.chart_explorer import CAREER_CHARTS, diagrams, restore_natal_markers, verified_natal_positions
from astai.evidence import ChartSnapshot
from astai.guide_provider import Provider, write
from astai.storage_config import MAX_GUIDE_USD
from astai.guide_writer import (
    INSTRUCTION, PROMPT_VERSION, TEMPLATE, ReportRevision, RuleLine, Usage,
    career_chart_trace, deterministic_draft, evidence_line, outline, period_keys, validate_draft,
)
from astai.private_store import JobSpec, PrivateStore, ReportBody

KIND = "career-guide.v1"
PROMPT_HASH = sha256(INSTRUCTION.encode()).hexdigest()


class JobPending(ValueError):
    pass


def generate(snapshot: ChartSnapshot, *, opt_in=False, provider=None, transport=None,
             recovered=False, chart_saved_at=None) -> ReportRevision:
    # Both public entry points load an owned snapshot or calculate it in-process.
    # Client-supplied packets, rule approvals, facts and drafts are never inputs.
    started = monotonic()
    provider = provider or Provider.configured()
    packet = build_career_packet(snapshot)
    options = outline(packet, snapshot)
    draft = None
    usage = Usage()
    mode = "offline"
    if opt_in:
        if recovered:
            usage = Usage(errors=("reclaimed_job_offline",), unconfirmed_max_usd=MAX_GUIDE_USD)
        else:
            draft, usage = asyncio.run(write(provider, options, transport=transport))
        mode = "provider" if draft else "offline fallback"
    draft = draft or deterministic_draft(options)
    validate_draft(draft, options)
    evidence = [evidence_line(k, v) for k, v in packet.facts.items()]
    evidence.extend(evidence_line(k, snapshot.facts[k]) for k in period_keys(snapshot))
    rules = []
    for finding in packet.findings:
        r = finding.rule
        rules.append(RuleLine(key=r.id, revision=r.revision, meaning=r.finding, direction=r.direction,
            source=r.source, locator=r.locator, school=r.school, tier=r.tier, family=r.family,
            fact_ids=tuple(finding.fact_ids), counterevidence=r.counterevidence, limit=r.limit,
            predicate=r.predicate, variant=f"{r.variant_status} · {r.variant}",
            review_record=f"{finding.approval.reviewer} · {finding.approval.record}"))
    meta = snapshot.chart.metadata
    positions = verified_natal_positions(snapshot.chart)
    uncertainty = snapshot.chart.input.birth_time_uncertainty_seconds
    precision = "Unspecified birth-time uncertainty" if uncertainty is None else f"Birth-time uncertainty ±{uncertainty:g} seconds"
    timing_audited = any(a.code == "VIMSHOTTARI" and a.status not in ("WARNING", "NOT_COMPUTED")
                         for a in snapshot.chart.audit)
    omissions = dict(packet.omissions)
    if not period_keys(snapshot):
        omissions.setdefault("vimshottari.MD_AD_PD", "Complete confirmed period chain unavailable at the chosen instant.")
    return ReportRevision(revision_id=uuid4().hex, chart_id=snapshot.chart_id, snapshot_id=snapshot.snapshot_id,
        as_of=snapshot.as_of, chart_saved_at=chart_saved_at, created_at=datetime.now(timezone.utc), engine_version=snapshot.engine_version,
        backend=meta.actual_ephemeris_backend, precision=precision,
        period_year_days=snapshot.chart.vimshottari.year_days if timing_audited else None,
        period_coverage_end=snapshot.chart.vimshottari.coverage_end if timing_audited else None,
        method_profile=f"{meta.zodiac} · {meta.ayanamsa} · {meta.parashari_house_system} · {meta.varga_profile} · {meta.node_model} nodes",
        rule_pack_hash=packet.rule_pack_hash, prompt_hash=PROMPT_HASH, requested_model=provider.model if opt_in else "offline",
        writer_model=provider.model if mode == "provider" else TEMPLATE,
        mode=mode, elapsed_ms=round(1000*(monotonic()-started)), usage=usage,
        confidence=packet.verdict.confidence, direction=packet.verdict.direction, rationale=packet.verdict.rationale,
        draft=draft, evidence=tuple(evidence), rules=tuple(rules),
        chart_trace=career_chart_trace(packet.facts), counted_techniques=len(packet.verdict.votes),
        kp=kp_tables(snapshot.chart), natal_positions=positions, diagrams=diagrams(snapshot.chart, snapshot.omissions, codes=CAREER_CHARTS, positions=positions), coverage=tuple(
            f"{r.rule_id} r{r.revision} · {r.review_status} · {r.state} · {', '.join(r.fact_ids)}" for r in packet.coverage),
        omissions=tuple(f"{key} · {value}" for key, value in sorted(omissions.items())))


def read_saved(store: PrivateStore, owner: str, run: str, report: str) -> ReportRevision:
    data = json.loads(store.export_report(owner, report, run))
    if data["versions"]["kind"] != KIND:
        raise LookupError("Career guide unavailable")
    revision = ReportRevision.model_validate(data["body"]["sections"]["guide"])
    if (revision.snapshot_id, revision.chart_id, revision.revision_id) != (
            data["snapshot_id"], data["chart_id"], data["report_id"]):
        raise ValueError("Career revision identity conflict")
    # Earlier career revisions stored selected facts only. Recover chart geometry
    # from the exact owned snapshot while keeping the original prose and rule record.
    missing_diagrams = "diagrams" not in revision.model_fields_set
    missing_natal = missing_diagrams or "natal_positions" not in revision.model_fields_set
    missing_kp = "kp" not in revision.model_fields_set
    if missing_natal or missing_kp:
        snapshot = store.load(owner, run)
        if (snapshot.chart_id, snapshot.snapshot_id) == (revision.chart_id, revision.snapshot_id):
            if missing_natal:
                positions = verified_natal_positions(snapshot.chart)
                charts = (diagrams(snapshot.chart, snapshot.omissions, codes=CAREER_CHARTS, positions=positions)
                          if missing_diagrams else restore_natal_markers(revision.diagrams, snapshot, positions))
                revision = revision.model_copy(update={"diagrams": charts, "natal_positions": positions})
            if missing_kp:
                revision = revision.model_copy(update={"kp": kp_tables(snapshot.chart)})
    return revision


def saved_guide(store: PrivateStore, owner: str, run: str, *, opt_in=False, generation_id: UUID | None = None,
                provider=None, transport=None, session_revision: ReportRevision | None = None):
    snapshot = store.load(owner, run)
    provider = provider or Provider.configured()
    pack = build_career_packet(snapshot)
    if session_revision is not None:
        # This parameter is private to the session UI. No endpoint accepts a report body.
        if session_revision.snapshot_id != snapshot.snapshot_id or session_revision.rule_pack_hash != pack.rule_pack_hash:
            raise ValueError("Session guide does not belong to the saved snapshot and catalogue")
        authoritative = generate(snapshot, provider=Provider())
        validate_draft(session_revision.draft, outline(pack, snapshot))
        for key in ("chart_id", "as_of", "rule_pack_hash", "evidence", "rules", "coverage", "omissions",
                    "confidence", "direction", "rationale", "diagrams", "natal_positions", "kp", "chart_trace", "counted_techniques", "precision", "method_profile", "engine_version",
                    "backend", "period_year_days", "period_coverage_end", "template", "prompt", "prompt_hash"):
            if getattr(session_revision, key) != getattr(authoritative, key):
                raise ValueError("Session guide evidence differs from the saved calculation")
        generation_id = UUID(session_revision.revision_id)
        model = session_revision.requested_model
    else:
        model = provider.model if opt_in else "offline"
    spec = JobSpec(kind=KIND, rule_version=pack.rule_pack_hash, model_version=model,
                   template_version=f"{TEMPLATE}/{PROMPT_VERSION}/{PROMPT_HASH}")
    job = store.create_job(owner, run, spec, generation_id=generation_id)
    claim = store.claim(owner, job)
    if claim is None:
        existing = store.completed_report(owner, job)
        if existing:
            return read_saved(store, owner, run, existing)
        raise JobPending("A guide for this request is being generated. Reopen it when ready.")
    saved_at = store.saved_at(owner, run)
    if opt_in and provider.available:
        # Leave time for fenced publication when the private store uses a short lease.
        provider = replace(provider, seconds=min(provider.seconds, claim.deadline - store.clock() - 0.25))
    revision = session_revision or generate(snapshot, opt_in=opt_in, provider=provider, transport=transport,
                                            recovered=claim.attempt > 1, chart_saved_at=saved_at)
    store.complete(owner, claim, ReportBody(sections={"guide": revision.model_dump(mode="json")}),
                   revision_id=UUID(revision.revision_id))
    return revision
