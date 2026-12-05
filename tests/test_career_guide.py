"""F4 end-to-end and adversarial claim tests using only fictitious charts and local transports."""
import asyncio
from dataclasses import replace
from functools import lru_cache
from io import BytesIO
import json
from pathlib import Path
import sys
from uuid import uuid4

from fastapi.testclient import TestClient
import httpx
from pypdf import PdfReader
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evaluation"))
import career_guide as evaluation

from astai import career_rules
from astai.api import app
from astai.career_guide import generate, saved_guide
from astai.guide_pdf import report_pdf
from astai.guide_provider import ENDPOINT, Provider
from astai.guide_writer import ReportRevision
from astai.private_store import PrivateStore, new_owner_key
from pydantic import ValidationError

PROVIDER = Provider(True, "glm-5.3", "fictional-sentinel")


@lru_cache
def charts():
    return dict(evaluation.held_out())


@pytest.fixture
def signed(monkeypatch):
    monkeypatch.setattr(career_rules, "APPROVALS", evaluation.approvals())


def pdf_pages(payload):
    pdf = PdfReader(BytesIO(payload))
    return pdf, "\n".join(p.extract_text() for p in pdf.pages)


def test_offline_real_catalogue_and_rendered_annex():
    snap = charts()[39]
    r = generate(snap)
    assert not r.rules and r.direction == "mixed" and r.confidence == "Low"
    assert r.mode == "offline" and r.usage.attempts == 0
    assert "no approved finding" in r.draft.sections[0].interpretation.lower()
    pdf, guide = pdf_pages(report_pdf(r))
    _, annex = pdf_pages(report_pdf(r, annex_only=True))
    assert "Should I change roles?" in guide and "Technical annex" in guide
    assert "Should I change roles?" not in annex and "Rule coverage" in annex
    house = next(f for f in r.evidence if f.key == "D1.H10")
    house_line = f"{house.key} · {house.value}"
    blind = evaluation.blind_record(r).split("Technical annex")[0]
    assert blind.count(r.chart_trace) == 1 and house_line not in blind
    without_trace = evaluation.blind_record(r.model_copy(update={"chart_trace": ""})).split("Technical annex")[0]
    assert house_line in without_trace
    for text in [guide, annex]:
        assert r.revision_id in text and r.as_of.isoformat() in text
        for row in r.evidence:
            assert row.key in text
    assert sum(len(p.get("/Annots", [])) for p in pdf.pages) >= 7
    assert report_pdf(r) == report_pdf(ReportRevision.model_validate_json(r.model_dump_json()))
    with pytest.raises(ValidationError):
        r.mode = "provider"


def response(model, body):
    return httpx.Response(200, json={"model": model, "choices": [{"message": {"content": body}}],
                                    "usage": {"prompt_tokens": 1600, "completion_tokens": 800}})


@pytest.mark.parametrize("failure", ["false meaning", "unmatched approved rule", "date", "wrong fact", "missing section", "duplicate", "bad json",
                                     "transport", "http", "oversize", "missing usage", "model mismatch", "timeout"])
def test_fallback_rejects_unsupported_outputs_and_hides_inputs(signed, failure):
    snap = charts()[39]
    calls = []
    async def fake(req):
        data = json.loads(req.content)
        assert req.url == ENDPOINT and req.headers["Authorization"] == "Bearer fictional-sentinel"
        body = req.content.decode()
        for private in [snap.chart.input.name, str(snap.chart.input.date_of_birth), str(snap.chart.input.time_of_birth),
                        snap.chart.input.place_name, str(snap.chart.input.latitude), str(snap.chart.input.longitude),
                        snap.as_of.isoformat(), snap.chart_id, snap.snapshot_id, PROVIDER.key]:
            assert private not in body
        groups = json.loads(data["messages"][1]["content"])["options"]
        sections = [g[0] for g in groups]
        assert sections[0]["finding_ids"] and sections[0]["fact_ids"]
        if calls:
            assert "invalid_draft_or_envelope" in data["messages"][-1]["content"]
            assert "promotion" not in data["messages"][-1]["content"]
        calls.append(1)
        if failure == "false meaning":
            # Same matched D9/D10 IDs, opposite doctrinal conclusion.
            sections[0]["interpretation"] = "D10 confirms unqualified vocational strength and D9 removes the strain."
        elif failure == "unmatched approved rule":
            sections[0]["finding_ids"] = ["career.d10.exalted"]
        elif failure == "date":
            sections[4]["interpretation"] += " A promotion is likely on 2028-02-02."
        elif failure == "wrong fact":
            sections[0]["fact_ids"] = sections[4]["fact_ids"]
        elif failure == "missing section":
            sections.pop()
        elif failure == "duplicate":
            sections[-1] = sections[0]
        elif failure == "bad json":
            return response(data["model"], "{")
        elif failure == "transport":
            raise httpx.ConnectError("transport detail must stay private")
        elif failure == "http":
            return httpx.Response(503)
        elif failure == "oversize":
            return httpx.Response(200, content=b"x"*100000)
        elif failure == "missing usage":
            return httpx.Response(200, json={"choices": []})
        elif failure == "timeout":
            await asyncio.sleep(1)
        return response("different" if failure == "model mismatch" else data["model"],
                        json.dumps({"schema_version": "career-draft.v1", "sections": sections}))
    cfg = replace(PROVIDER, seconds=.1) if failure == "timeout" else PROVIDER
    r = generate(snap, opt_in=True, provider=cfg, transport=httpx.MockTransport(fake))
    assert r.mode == "offline fallback" and r.draft == generate(snap).draft
    assert 1 <= len(calls) == r.usage.attempts <= 2
    assert r.usage.estimated_usd + r.usage.unconfirmed_max_usd <= 0.10
    assert r.usage.errors and "sentinel" not in r.model_dump_json()


def test_repair_and_rate_limit_backoff_once(signed):
    snap = charts()[39]
    for rate_limit in (True, False):
        calls = []
        def fake(req):
            calls.append(1)
            if len(calls) == 1:
                return httpx.Response(429, headers={"Retry-After": "0"}) if rate_limit else response(PROVIDER.model, "null")
            return evaluation.mock_endpoint(1).handle_request(req)
        r = generate(snap, opt_in=True, provider=PROVIDER, transport=httpx.MockTransport(fake))
        assert r.mode == "provider" and r.writer_model == PROVIDER.model
        assert r.usage.attempts == 2 and r.usage.errors
        assert r.draft.sections[5].experiment != generate(snap).draft.sections[5].experiment


def test_disabled_consent_and_cost_bound_make_no_requests():
    def fail(req):
        pytest.fail("Unexpected network call")
    for cfg, consent in [(PROVIDER, False), (replace(PROVIDER, enabled=False), True),
                         (replace(PROVIDER, key=""), True), (replace(PROVIDER, max_cost=0.00001), True)]:
        r = generate(charts()[3], opt_in=consent, provider=cfg, transport=httpx.MockTransport(fail))
        assert r.usage.attempts == 0 and r.mode.startswith("offline")


def test_library_idempotency_reopen_export_and_ownership(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTAI_STORE_DIR", str(tmp_path))
    api = TestClient(app)
    store = PrivateStore(tmp_path)
    a, b = new_owner_key(), new_owner_key()
    snap = charts()[3]
    run, other, also_a = store.save(a, snap), store.save(b, snap), store.save(a, charts()[2])
    url = f"/v1/library/{run}/career-guide"
    auth = {"Authorization": "Bearer " + a}
    first = api.post(url, headers=auth, json={}).json()
    assert api.post(url, headers=auth, json={}).json() == first
    nonce = {"generation_id": str(uuid4())}
    second = api.post(url, headers=auth, json=nonce).json()
    assert first["revision_id"] != second["revision_id"]
    assert api.post(url, headers=auth, json=nonce).json() == second
    resource = url + "/" + first["revision_id"]
    assert api.get(resource, headers=auth).json() == first
    for fmt in ("pdf", "annex"):
        raw = api.get(resource, headers=auth, params={"format": fmt})
        assert raw.headers["content-type"] == "application/pdf" and "no-store" in raw.headers["cache-control"]
        text = pdf_pages(raw.content)[1]
        assert first["revision_id"] in text and raw.headers["X-AstAI-Chart-Saved-At"] in text
    for attack, owner in [(resource, b), (resource.replace(run, other), b), (resource.replace(run, also_a), a)]:
        assert api.get(attack, headers={"Authorization": "Bearer "+owner}, params={"format": "pdf"}).status_code == 404
    assert api.post(url, headers=auth, json={"findings":[]}).status_code == 422
    assert api.post(url, headers={"Authorization":"Bearer "+b}, json={}).status_code == 404
    store.delete(a, run)
    assert api.get(resource, headers=auth).status_code == 404
    assert store.load(b, other).model_dump(mode="json") == snap.model_dump(mode="json")


def test_owned_provider_failure_preserves_existing_revision_and_chart(tmp_path):
    snap = charts()[3]
    store = PrivateStore(tmp_path)
    owner = new_owner_key()
    run = store.save(owner, snap)
    first = saved_guide(store, owner, run)
    def refuse(req):
        raise httpx.ReadTimeout("connection interrupted")
    second = saved_guide(store, owner, run, opt_in=True, provider=PROVIDER, transport=httpx.MockTransport(refuse))
    assert second.mode == "offline fallback" and store.load(owner, run).model_dump(mode="json") == snap.model_dump(mode="json")
    assert store.list_reports(owner, run) == [first.revision_id, second.revision_id]


def test_held_out_blind_run_and_release_budgets(signed, tmp_path):
    summary = evaluation.run(tmp_path)
    assert summary["cases"] == 12 and summary["blind_outputs_checked"] == 60
    assert summary["observed_modes"] == {"offline": 12, "provider": 48}
    assert summary["real_provider_spend_usd"] == 0
    assert all(m["p95_ms"] <= 90000 and m["max_estimated_usd_per_guide"] <= .10 for m in summary["metrics"].values())
    for sheet in (tmp_path / "blind").glob("*.txt"):
        text = sheet.read_text()
        assert "glm-" not in text and "Deterministic offline writer" not in text
        assert "SIDEREAL_STANDARD" in text and "/whole_sign_houses/" in text
    assert len({s.snapshot_id for s in charts().values()}) == 12


def test_ui_generate_export_regenerate_save_and_reopen(tmp_path, monkeypatch):
    from test_private_library_ui import calculate, click, start_app
    monkeypatch.setenv("ASTAI_STORE_DIR", str(tmp_path / "device"))
    ui = start_app()
    calculate(ui, "Synthetic guide reader")
    click(ui, "Generate career guide")
    first = ui.session_state["session_guides"][0]
    click(ui, "Recalculate Kundali")
    assert ui.session_state["session_guides"][0] == first
    assert first.mode == "offline" and not (tmp_path / "device").exists()
    next(w for w in ui.checkbox if w.label == "Prepare PDF downloads").check().run()
    assert sum("data:application/pdf" in w.value and first.revision_id in w.value for w in ui.markdown) == 2
    click(ui, "Generate another career guide revision")
    second = ui.session_state["session_guides"][-1]
    assert second.revision_id != first.revision_id
    click(ui, "Save on this device")
    click(ui, "Open saved chart")
    picker = next(w for w in ui.selectbox if w.label == "Saved career guide revision")
    assert picker.options == [second.revision_id, first.revision_id]
    picker.select(first.revision_id).run()
    assert any("Chart saved " in row.value and "T" in row.value for row in ui.caption)
    assert any(first.revision_id in row.value for row in ui.caption)
    click(ui, "Generate another career guide revision")
    assert len(next(w for w in ui.selectbox if w.label == "Saved career guide revision").options) == 3
    ui.sidebar.text_input[0].input("Edited alias").run()
    assert not any("Generate another career guide" in w.label for w in ui.button)
    assert not any("data:application/pdf" in w.value for w in ui.markdown)


def test_session_transfer_rechecks_semantics_and_facts(signed, tmp_path):
    snap = charts()[39]
    store = PrivateStore(tmp_path)
    owner = new_owner_key()
    run = store.save(owner, snap)
    r = generate(snap)
    forged = r.draft.sections[0].model_copy(update={"interpretation": "Career advancement is certain."})
    draft = r.draft.model_copy(update={"sections": (forged, *r.draft.sections[1:])})
    for invalid in (r.model_copy(update={"draft": draft}), r.model_copy(update={"evidence": ()})):
        with pytest.raises(ValueError):
            saved_guide(store, owner, run, session_revision=invalid)
    assert not store.list_reports(owner, run)


def test_competing_submissions_never_bill_twice(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from astai.career_guide import JobPending
    store, owner = PrivateStore(tmp_path), new_owner_key()
    run = store.save(owner, charts()[39])
    started, release = Event(), Event()
    calls = []
    def wait_for_duplicate(req):
        calls.append(1)
        started.set()
        assert release.wait(5)
        return evaluation.mock_endpoint(0).handle_request(req)
    def submit():
        return saved_guide(store, owner, run, opt_in=True, provider=PROVIDER,
                           transport=httpx.MockTransport(wait_for_duplicate))
    with ThreadPoolExecutor(1) as pool:
        job = pool.submit(submit)
        try:
            assert started.wait(5)
            with pytest.raises(JobPending):
                submit()
        finally:
            release.set()
        first = job.result()
    assert submit() == first and len(calls) == 1


def test_erasing_a_chart_during_generation_prevents_late_publication(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    writer = PrivateStore(tmp_path)
    library = PrivateStore(tmp_path)
    owner = new_owner_key()
    run = writer.save(owner, charts()[39])
    previous = saved_guide(writer, owner, run)
    in_flight, resume = Event(), Event()

    def delayed_response(request):
        in_flight.set()
        assert resume.wait(10)
        return evaluation.mock_endpoint(0).handle_request(request)

    with ThreadPoolExecutor(1) as pool:
        pending = pool.submit(saved_guide, writer, owner, run, opt_in=True, provider=PROVIDER,
                              transport=httpx.MockTransport(delayed_response))
        try:
            assert in_flight.wait(10)
            library.delete(owner, run)
        finally:
            resume.set()
        with pytest.raises(LookupError):
            pending.result(timeout=10)

    reopened = PrivateStore(tmp_path)
    assert reopened.list_runs(owner) == []
    assert reopened.pending_jobs(owner) == []
    assert reopened.list_reports(owner, run) == []
    with pytest.raises(LookupError):
        reopened.export_report(owner, previous.revision_id)


def test_provider_crash_reclaim_stays_within_original_budget(tmp_path):
    now = [1000.]
    store = PrivateStore(tmp_path, clock=lambda: now[0])
    owner = new_owner_key()
    run = store.save(owner, charts()[3])
    class SimulatedCrash(Exception):
        pass
    def crashed(req):
        raise SimulatedCrash
    with pytest.raises(SimulatedCrash):
        saved_guide(store, owner, run, opt_in=True, provider=PROVIDER, transport=httpx.MockTransport(crashed))
    now[0] += store.config.lease_seconds + 1
    r = saved_guide(store, owner, run, opt_in=True, provider=PROVIDER, transport=httpx.MockTransport(crashed))
    assert r.mode == "offline fallback" and r.usage.errors == ("reclaimed_job_offline",)
    assert store.load(owner, run).snapshot_id == r.snapshot_id


def test_expired_first_job_allows_new_ui_request_and_resets_consent(tmp_path, monkeypatch):
    from test_private_library_ui import calculate, click, start_app
    from astai.private_store import ExpiredJob
    import astai.guide_ui as module
    monkeypatch.setenv("ASTAI_STORE_DIR", str(tmp_path / "device"))
    monkeypatch.setattr(Provider, "configured", classmethod(lambda cls: PROVIDER))
    ui = start_app()
    calculate(ui, "Synthetic retry")
    click(ui, "Save on this device")
    backend = module.saved_guide
    calls = []
    def run(*args, **kw):
        calls.append((kw["generation_id"], kw["opt_in"]))
        if len(calls) == 1:
            raise ExpiredJob("test expiry")
        return backend(*args, **kw, transport=evaluation.mock_endpoint(0))
    monkeypatch.setattr(module, "saved_guide", run)
    next(w for w in ui.checkbox if w.label.startswith("Send approved")).check().run()
    click(ui, "Generate career guide")
    assert next(w for w in ui.checkbox if w.label.startswith("Send approved")).value is False
    next(w for w in ui.checkbox if w.label.startswith("Send approved")).check().run()
    click(ui, "Start a new guide after the expired request")
    assert calls[0] == (None, True) and calls[1][0] is not None and calls[1][1]
    assert next(w for w in ui.checkbox if w.label.startswith("Send approved")).value is False


def test_omitted_timeline_and_unsupported_roles_have_no_evidence_labels(signed):
    r = generate(charts()[2])
    assert r.period_year_days is None and r.period_coverage_end is None
    roles = next(s for s in r.draft.sections if s.id == "roles")
    assert not roles.finding_ids and not roles.fact_ids
    assert "lack a reviewed rule" in roles.limitation
    assert all(not f.key.startswith("vimshottari.") for f in r.evidence)


def test_fallback_guides_excluded_from_live_candidate_quality(signed, tmp_path, monkeypatch):
    monkeypatch.setattr(Provider, "configured", classmethod(lambda cls: replace(PROVIDER, max_cost=.000001)))
    async def no_calls(*args):
        pytest.fail("Budget gate must avoid live transport")
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", no_calls)
    summary = evaluation.run(tmp_path, live=True)
    assert not summary["models_evaluated_live"]
    assert summary["accepted_candidate_drafts"] == {"glm-5.3-flash": 0, "glm-5.3": 0}
    assert summary["observed_modes"] == {"offline": 12, "offline fallback": 48}
    assert "glm-5.3" not in summary["metrics"]
