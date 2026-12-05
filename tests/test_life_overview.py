from datetime import timedelta
from functools import lru_cache
from io import BytesIO
from itertools import islice
from uuid import uuid4

from fastapi.testclient import TestClient
from pypdf import PdfReader
import pytest

from astai import life_rules
from astai.api import app, chart_snapshot
from astai.career_rules import Approval
from astai.chart_explorer import diagrams, enabled_views, period_rows
from astai.evidence import Omission, SnapshotRequest, project_snapshot
from astai.life_report import generate_life, read_saved_life, saved_life, validate_life_draft
from astai.private_store import PrivateStore, new_owner_key


from synthetic.chart_inputs import chart_requests


def test_offline_overview_for_selected_calculation():
    api = TestClient(app)
    request = next(chart_requests(seed=505))
    snapshot = api.post("/v1/chart/snapshot", json=request).json()
    response = api.post("/v1/life/overview", json=request)
    assert response.status_code == 200
    report = response.json()
    assert (report["chart_id"], report["snapshot_id"]) == (snapshot["chart_id"], snapshot["snapshot_id"])
    chapters = report["draft"]["sections"]
    assert [c["id"] for c in chapters] == [
        "overview",
        "identity",
        "learning",
        "work",
        "relationships",
        "home",
        "resources",
        "wellbeing",
        "later_life",
    ]
    assert not report["findings"] and all(c["omission"] for c in chapters[1:])
    assert len(set(c["reflection"] for c in chapters)) == len(chapters)
    assert len(report["timeline"]) >= 9 and report["mode"] == "offline"


@lru_cache
def sample(index):
    req = next(islice(chart_requests(seed=505), index, None))
    return chart_snapshot(SnapshotRequest(**req))


# Held apart from the writer. Values inspected in each fictional chart's D1 house table.
@pytest.mark.parametrize(
    "domain,index,sign,body",
    [
        ("identity", 19, "Capricorn", "Sun"),
        ("learning", 15, "Cancer", "Mercury"),
        ("work", 2, "Pisces", "Saturn"),
        ("relationships", 2, "Sagittarius", "Venus"),
        ("home", 3, "Cancer", "Moon"),
        ("resources", 33, "Capricorn", "Jupiter"),
        ("wellbeing", 10, "Virgo", "Moon"),
        ("later_life", 10, "Sagittarius", "Jupiter"),
    ],
)
def test_reviewed_rule_and_worked_counterexample(monkeypatch, domain, index, sign, body):
    rule = next(r for r in life_rules.RULES if r.domain == domain)
    yes, no = sample(index), sample(0)
    assert yes.chart.whole_sign_houses[rule.house - 1].sign == sign
    assert body in yes.chart.whole_sign_houses[rule.house - 1].planets
    assert body not in no.chart.whole_sign_houses[rule.house - 1].planets
    assert not generate_life(yes).findings
    monkeypatch.setitem(
        life_rules.APPROVALS,
        rule.key,
        Approval(rule_digest=rule.fingerprint, reviewer="Synthetic reviewer", record="Test scope only"),
    )
    accepted = generate_life(yes)
    ch = next(c for c in accepted.draft.sections if c.id == domain)
    assert ch.introduction.startswith(rule.introduction) and ch.reflection == rule.reflection
    assert ch.finding_ids == (rule.key,) and accepted.findings[0].fact_id in ch.fact_ids
    assert accepted.findings[0].meaning == rule.reading and not generate_life(no).findings
    withheld = yes.model_copy(
        update={"omissions": {**yes.omissions, f"D1.H{rule.house}": Omission(reason="synthetic gate")}}
    )
    assert not generate_life(withheld).findings
    updated = rule.model_copy(update={"reading": "Changed meaning"})
    monkeypatch.setattr(life_rules, "RULES", (updated,))
    assert not generate_life(yes).findings


CODES = (
    "D1",
    "D2",
    "D3",
    "D4",
    "D7",
    "D9",
    "D10",
    "D12",
    "D16",
    "D20",
    "D24",
    "D27",
    "D30",
    "D40",
    "D45",
    "D60",
)


def test_all_diagrams_and_period_drilldown_match_original_rows():
    chart = sample(0).chart
    projection = diagrams(chart)
    assert tuple(d.code for d in projection) == CODES
    for d, v in zip(projection, chart.shodashavarga, strict=True):
        assert len(d.cells) == 12 and next(c.sign for c in d.cells if c.house == 1) == v.ascendant_sign
        plotted = sorted((b, c.sign, c.house) for c in d.cells for b in c.bodies)
        assert plotted == sorted((p.body, p.sign, p.house) for p in v.placements)
    md = period_rows(chart, "MD")
    assert md[0].lord == md[-1].lord == "Mars"
    for selected in md:
        for child in period_rows(chart, "AD", selected):
            assert selected.start <= child.start < child.end <= selected.end
            pd = period_rows(chart, "PD", child)
            assert pd[0].start == child.start and pd[-1].end <= child.end
            horizon = chart.vimshottari.coverage_end
            assert min(pd[-1].end, horizon) == min(child.end, horizon)
            assert all(p.parents == (selected.lord, child.lord) for p in pd)
    assert not md[0].contains(md[0].end) and md[1].contains(md[0].end)
    assert len(enabled_views(chart)) == 10


def test_partial_and_empty_optional_capabilities():
    base = sample(0)
    empty = base.chart.model_copy(deep=True)
    empty.shodashavarga.clear()
    empty.vargas.clear()
    empty.whole_sign_houses.clear()
    empty.vimshottari.mahadashas.clear()
    empty.vimshottari.antardashas.clear()
    empty.vimshottari.pratyantardashas.clear()
    for a in empty.audit:
        if a.code in ("VIMSHOTTARI", "ASHTAKAVARGA_RAW"):
            a.status = "NOT_COMPUTED"
    snap = project_snapshot(empty, base.as_of)
    report = generate_life(snap)
    assert not report.diagrams and not report.evidence and not report.timeline
    assert not report.findings and all(c.period is None for c in report.checkpoints)
    assert all(c.omission and not c.fact_ids for c in report.draft.sections[1:])
    assert not {"Shodashavarga", "Vimshottari", "Ashtakavarga", "Lagna (D1)"}.intersection(
        n for _, n, _ in enabled_views(empty)
    )
    partial = base.chart.model_copy(deep=True)
    partial.shodashavarga = [v for v in partial.shodashavarga if v.varga == "D1"]
    partial.vimshottari.antardashas.clear()
    r = generate_life(project_snapshot(partial, base.as_of))
    assert len(r.diagrams) == 1 and len(r.timeline) > 1 and not r.subperiods
    assert "D24" in next(c.omission for c in r.draft.sections if c.id == "learning")
    assert not period_rows(partial, "AD", r.timeline[0])
    outside = generate_life(
        project_snapshot(base.chart, base.chart.vimshottari.coverage_end + timedelta(days=1))
    )
    checkpoint = next(c for c in outside.checkpoints if c.title == "Selected analysis instant")
    assert checkpoint.period is None
    assert "unavailable" in checkpoint.reflection
    assert "calculated periods for the selected date" not in outside.draft.sections[0].introduction


def test_saved_life_exports_and_chart_ownership(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTAI_STORE_DIR", str(tmp_path))
    api = TestClient(app)
    store = PrivateStore(tmp_path)
    a, b = new_owner_key(), new_owner_key()
    run = store.save(a, sample(0))
    other = store.save(a, sample(2))
    url = f"/v1/library/{run}/life-overview"
    auth = {"Authorization": "Bearer " + a}
    r = api.post(url, headers=auth, json={}).json()
    assert api.post(url, headers=auth, json={}).json() == r
    second = api.post(url, headers=auth, json={"generation_id": str(uuid4())}).json()
    assert second["revision_id"] != r["revision_id"]
    base = url + "/" + r["revision_id"]
    assert api.get(base, headers=auth).json() == r
    for fmt in ("annex", "pdf"):
        res = api.get(base, headers=auth, params={"format": fmt})
        assert res.status_code == 200 and "no-store" in res.headers["Cache-Control"]
        pages = [p.extract_text() for p in PdfReader(BytesIO(res.content)).pages]
        text = "\n".join(pages)
        assert (
            r["revision_id"] in text
            and r["chart_id"] in text
            and res.headers["X-AstAI-Chart-Saved-At"] in text
        )
        assert "D60" in text and "Period register" in text and sum("Exclusive end" in p for p in pages) > 1
        if fmt == "annex":
            assert "Executive overview" not in text
        else:
            assert all(c["title"] in text for c in r["draft"]["sections"]) and "Calendar age 80" in text
    assert api.get(base, headers={"Authorization": "Bearer " + b}).status_code == 404
    assert api.get(base.replace(run, other), headers=auth).status_code == 404
    assert api.get(base.replace("life-overview", "career-guide"), headers=auth).status_code == 404
    forged = generate_life(sample(0)).model_copy(
        update={"findings": generate_life(sample(0)).findings, "timeline": ()}
    )
    with pytest.raises(ValueError):
        saved_life(store, a, run, session_revision=forged)
    store.delete(a, run)
    assert api.get(base, headers=auth).status_code == 404


def test_three_destinations_chart_switch_and_saved_session(tmp_path, monkeypatch):
    from test_private_library_ui import calculate, click, revision_picker, start_app

    monkeypatch.setenv("ASTAI_STORE_DIR", str(tmp_path / "device"))
    ui = start_app()
    calculate(ui, "Synthetic life A")
    analysis = ui.text_input(key="astai_analysis_time").value
    ui.text_input(key="astai_analysis_time").input("invalid instant").run()
    assert not ui.exception and ui.selectbox(key="selected_varga_code").options
    assert not any(b.label == "Generate life overview" for b in ui.button)
    ui.text_input(key="astai_analysis_time").input(analysis).run()
    top = [tab.label for tab in ui.tabs]
    assert all(
        n in top for n in ("Career guide", "Life overview", "Charts and periods", "Vimshottari", "Audit")
    )
    picker = ui.selectbox(key="selected_varga_code")
    assert tuple(picker.options) == CODES
    for code in CODES:
        ui.selectbox(key="selected_varga_code").select(code).run()
        assert not ui.exception
        assert any(
            "data:image/svg+xml" in m.value and f'alt="{code} Whole Sign chart' in m.value
            for m in ui.markdown
        )
    click(ui, "Generate life overview")
    first = ui.session_state["session_life"][0]
    assert not (tmp_path / "device").exists()
    click(ui, "Save on this device")
    run_a = revision_picker(ui).value
    click(ui, "Open saved chart")
    assert any(first.revision_id in c.value and first.chart_id in c.value for c in ui.caption)
    ui.sidebar.text_input[0].input("Synthetic life B").run()
    assert not any(first.revision_id in c.value for c in ui.caption)
    click(ui, "Recalculate Kundali")
    assert not any(first.revision_id in str(m.value) for m in (*ui.markdown, *ui.caption))
    click(ui, "Generate life overview")
    second = ui.session_state["session_life"][0]
    assert first.chart_id != second.chart_id and first.revision_id != second.revision_id
    click(ui, "Save on this device")
    revision_picker(ui).select(run_a).run()
    click(ui, "Open saved chart")
    assert any(first.revision_id in c.value for c in ui.caption)
    assert not any(second.revision_id in c.value for c in ui.caption)
    click(ui, "Delete saved chart and reports")
    assert "session_life" not in ui.session_state


def test_leap_day_life_course_is_chronological_and_bound_to_original_periods():
    req = next(chart_requests(seed=505))
    req["birth"].update(date_of_birth="2000-02-29", time_of_birth="12:00:00")
    r = generate_life(chart_snapshot(SnapshotRequest(**req)))
    assert list(r.checkpoints) == sorted(r.checkpoints, key=lambda c: c.instant)
    later = next(c for c in r.checkpoints if c.title == "Calendar age 65")
    assert later.instant.date().isoformat() == "2065-02-28" and later.period.contains(later.instant)
    assert len({c.reflection for c in r.checkpoints}) == len(r.checkpoints)


def test_incomplete_or_excluded_body_cannot_look_like_an_empty_sign():
    snap = sample(0)
    chart = snap.chart.model_copy(deep=True)
    d24 = next(v for v in chart.shodashavarga if v.varga == "D24")
    d24.placements.pop()
    r = generate_life(project_snapshot(chart, snap.as_of))
    assert set(CODES) - {d.code for d in r.diagrams} == {"D24"}
    assert "D24" in next(c.omission for c in r.draft.sections if c.id == "learning")
    omissions = {**snap.omissions, "D10.Moon.placement": Omission(reason="withheld body")}
    r = generate_life(snap.model_copy(update={"omissions": omissions}))
    assert "D10" not in {d.code for d in r.diagrams}


def test_partial_subperiod_register_reports_the_specific_gap_and_reuses_admitted_fact():
    base = sample(0)
    chart = base.chart.model_copy(deep=True)
    chart.shodashavarga = [v for v in chart.shodashavarga if v.varga != "D10"]
    current = next(p for p in chart.vimshottari.antardashas if p.start <= base.as_of < p.end)
    chart.vimshottari.antardashas.remove(current)
    snapshot = project_snapshot(chart, base.as_of)
    r = generate_life(snapshot)
    work = next(ch for ch in r.draft.sections if ch.id == "work")
    assert "D10.Jupiter.placement" in work.fact_ids and "unavailable in D10" not in work.omission
    fact = next(f for f in r.evidence if f.key == "D10.Jupiter.placement")
    assert fact.sources == tuple(snapshot.facts[fact.key].sources)
    assert any(current.start.isoformat() in msg and current.end.isoformat() in msg for msg in r.omissions)


def test_reopening_ambiguous_birth_time_preserves_original_report(tmp_path):
    req = next(chart_requests(seed=505))
    req["birth"].update(
        date_of_birth="1945-10-14", time_of_birth="23:30:00", timezone="Asia/Kolkata", timezone_fold=1
    )
    snap = chart_snapshot(SnapshotRequest(**req))
    first = generate_life(snap)
    store, owner = PrivateStore(tmp_path), new_owner_key()
    run = store.save(owner, snap)
    saved = saved_life(store, owner, run, session_revision=first)
    assert saved.revision_id == first.revision_id
    assert read_saved_life(store, owner, run, first.revision_id).model_dump(mode="json") == first.model_dump(
        mode="json"
    )


def test_life_writer_rejects_false_meanings_and_misplaced_valid_ids(monkeypatch):
    snap = sample(19)
    rule = next(r for r in life_rules.RULES if r.domain == "identity")
    monkeypatch.setitem(
        life_rules.APPROVALS,
        rule.key,
        Approval(rule_digest=rule.fingerprint, reviewer="Test reviewer", record="Fictional approval"),
    )
    report = generate_life(snap)
    chapters, facts = report.draft.sections, report.evidence
    (finding,) = report.findings
    wrong = finding.model_copy(update={"meaning": "This placement identifies a profession."})
    with pytest.raises(ValueError):
        validate_life_draft(snap, report.draft, facts, (wrong,))
    for i, change in (
        (1, {"introduction": "This position guarantees a leadership role."}),
        (1, {"fact_ids": chapters[2].fact_ids}),
        (2, {"omission": None}),
    ):
        altered = list(chapters)
        altered[i] = chapters[i].model_copy(update=change)
        with pytest.raises(ValueError):
            validate_life_draft(
                snap, report.draft.model_copy(update={"sections": tuple(altered)}), facts, report.findings
            )
    forged = facts[0].model_copy(update={"sources": facts[-1].sources})
    with pytest.raises(ValueError):
        validate_life_draft(snap, report.draft, (forged, *facts[1:]), report.findings)


def test_period_browser_leaves_missing_active_child_unselected():
    from test_private_library_ui import calculate, start_app

    ui = start_app()
    calculate(ui, "Fictional missing subperiod")
    chart = ui.session_state["astai_chart"].model_copy(deep=True)
    periods = chart.vimshottari.antardashas
    removed = periods.pop(len(periods) // 2)
    midpoint = removed.start + (removed.end - removed.start) / 2
    ui.session_state["astai_chart"] = chart
    ui.text_input(key="astai_analysis_time").input(midpoint.isoformat()).run()
    assert not ui.exception
    assert any("No audited subperiod covers the pinned instant" in note.value for note in ui.info)
    ad = next(box for box in ui.selectbox if box.label == "Select subperiod (AD)")
    assert ad.value is None and ad.options
    assert not any(box.label == "Select sub-subperiod (PD)" for box in ui.selectbox)
    ad.set_value(0).run()
    assert not ui.exception and any(box.label == "Select sub-subperiod (PD)" for box in ui.selectbox)
