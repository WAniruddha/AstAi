"""Chart-first reader checks on the stored and printable representation of fictional charts."""

from collections import Counter
from io import BytesIO
import json
from pathlib import Path
from uuid import UUID

from pypdf import PdfReader
import pytest
from reportlab.graphics.shapes import String
from reportlab.pdfbase.pdfmetrics import stringWidth

from astai import career_rules
from astai.api import chart_snapshot
from astai.career_guide import KIND, generate, read_saved, saved_guide
from astai.chart_explorer import report_charts
from astai.chart_layout import BODIES, chart_drawing
from astai.engine.constants import SIGNS
from astai.evidence import SnapshotRequest
from astai.guide_pdf import report_pdf
from astai.guide_writer import reading_label
from astai.life_pdf import life_pdf
from astai.life_report import generate_life
from astai.private_store import JobSpec, PrivateStore, ReportBody, new_owner_key
from astai.presentation import planet_label


CASES = json.loads((Path(__file__).parent / "synthetic" / "career_worked_examples.json").read_text())


def example(name):
    return chart_snapshot(SnapshotRequest(**CASES[name]["request"]))


@pytest.mark.parametrize("case,label", [
    ("agreement", "Support predominates"), ("tension", "Mixed indications"),
    ("insufficient", "Insufficient reviewed evidence"),
])
def test_opening_distinguishes_reviewed_support_conflict_and_shortage(case, label, monkeypatch):
    requested = {key for data in CASES.values() for key in data["expected"]["rules"]}
    approvals = {r.id: career_rules.Approval(reviewer="Test only", record="Fictional comparison",
                                             rule_digest=career_rules.rule_digest(r))
                 for r in career_rules.RULES if r.id in requested}
    monkeypatch.setattr(career_rules, "APPROVALS", approvals)
    revision = generate(example(case))
    assert reading_label(revision).startswith(label)
    assert revision.draft.sections[0].experiment
    assert {r.key for r in revision.rules} == set(CASES[case]["expected"]["rules"])
    if case == "tension":
        assert "Pause" in revision.draft.sections[0].experiment
    if case == "insufficient":
        assert revision.counted_techniques == 0
    assert "D10" in revision.chart_trace


def test_primary_pdf_charts_and_missing_division():
    snapshot = example("agreement")
    career, life = generate(snapshot), generate_life(snapshot)
    for payload in (report_pdf(career), report_pdf(career, annex_only=True),
                    life_pdf(life), life_pdf(life, annex_only=True)):
        pages = PdfReader(BytesIO(payload)).pages
        front = pages[0].extract_text()
        assert "D1 · Lagna" in front and "D9 · Navamsha" in front
        assert "D10 · Dashamsha" in "\n".join(p.extract_text() for p in pages)
    assert tuple(c.code for c in career.diagrams) == ("D1", "D9", "D10")
    assert all(c in life.diagrams for c in career.diagrams)
    assert not career.rules and "mixed direction" not in PdfReader(BytesIO(report_pdf(career))).pages[0].extract_text()
    work = next(ch for ch in life.draft.sections if ch.id == "work")
    assert "D10" in work.introduction and "decision open" in work.introduction and work.omission
    partial = snapshot.model_copy(deep=True)
    partial.omissions["D9"] = next(iter(partial.omissions.values()))
    partial_report = generate(partial)
    assert "D9" not in {d.code for d in partial_report.diagrams}
    assert "D9" not in partial_report.chart_trace
    front = PdfReader(BytesIO(report_pdf(partial_report))).pages[0].extract_text()
    assert "D9 · Complete house placements are unavailable" in " ".join(front.split())


def test_old_saved_career_revision_uses_its_exact_snapshot_and_original_prose(tmp_path):
    snapshot = example("agreement")
    store, owner = PrivateStore(tmp_path), new_owner_key()
    run = store.save(owner, snapshot)
    report = generate(snapshot)
    historical = report.model_dump(mode="json", exclude={"diagrams", "chart_trace", "counted_techniques"})
    historical["template"] = "career-guide.en.v1.1"
    historical["draft"]["sections"][0]["interpretation"] = "Original archived wording."
    spec = JobSpec(kind=KIND, model_version="offline", rule_version=report.rule_pack_hash, template_version=historical["template"])
    job = store.create_job(owner, run, spec)
    store.complete(owner, store.claim(owner, job), ReportBody(sections={"guide": historical}),
                   revision_id=UUID(report.revision_id))
    before = store.export_report(owner, report.revision_id, run)
    reopened = read_saved(store, owner, run, report.revision_id)
    assert not reopened.diagrams
    display = report_charts(reopened, snapshot)
    assert display.diagrams == report.diagrams and snapshot.chart_id in display.source_note
    assert not report_charts(reopened, example("tension")).diagrams
    assert reopened.draft.sections[0].interpretation == "Original archived wording."
    assert store.export_report(owner, report.revision_id, run) == before
    foreign = generate(example("tension"))
    forged = report.model_copy(update={"diagrams": foreign.diagrams})
    with pytest.raises(ValueError, match="evidence differs"):
        saved_guide(store, owner, run, session_revision=forged)


def test_dense_and_empty_labels_fit_the_correct_fixed_house():
    chart = generate(example("agreement")).diagrams[0]
    tl, top, tr = (0, 0), (2, 0), (4, 0)
    left, centre, right = (0, 2), (2, 2), (4, 2)
    bl, bottom, br = (0, 4), (2, 4), (4, 4)
    ul, ur, ll, lr = (1, 1), (3, 1), (1, 3), (3, 3)
    houses = [(top, ur, centre, ul), (tl, top, ul), (tl, ul, left), (left, ul, centre, ll),
              (left, ll, bl), (bl, ll, bottom), (ll, centre, lr, bottom), (bottom, lr, br),
              (br, lr, right), (centre, ur, right, lr), (right, ur, tr), (tr, ur, top)]

    def inside(poly, x, y):
        sides = [(b[0]-a[0])*(y-a[1]) - (b[1]-a[1])*(x-a[0]) for a, b in zip(poly, poly[1:] + poly[:1])]
        return min(sides) >= 0 or max(sides) <= 0

    size = 210
    labels = {body: planet_label(body, flags, compact=True) for body, flags in chart.planet_markers.items()}
    for crowded in range(1, 13):
        cells = tuple(c.model_copy(update={"bodies": BODIES if c.house == crowded else ()}) for c in chart.cells)
        drawing = chart_drawing(chart.model_copy(update={"cells": cells}), size, caption=False)
        found = {n: [] for n in range(1, 13)}
        for item in drawing.contents:
            if not isinstance(item, String):
                continue
            width = stringWidth(item.text, item.fontName, item.fontSize)
            corners = [(4*x/size, 4*(1-y/size)) for x in (item.x-width/2, item.x+width/2)
                       for y in (item.y-item.fontSize*.23, item.y+item.fontSize*.8)]
            matches = [n for n, polygon in enumerate(houses, 1) if all(inside(polygon, x, y) for x, y in corners)]
            assert len(matches) == 1
            found[matches[0]].extend(item.text.split())
        for cell in cells:
            assert Counter(found[cell.house]) == Counter(
                [str(SIGNS.index(cell.sign)+1), *(labels.get(body, body[:2]) for body in cell.bodies)]
            )
