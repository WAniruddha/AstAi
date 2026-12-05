"""Lahiri position subdivisions, classical D1 states and their reader representations."""

import base64
from datetime import datetime, timezone
from fractions import Fraction
from functools import lru_cache
import gzip
from io import BytesIO
import json
from math import inf, nextafter
from pathlib import Path
import re
from uuid import UUID
from xml.etree import ElementTree

from pypdf import PdfReader
import pytest

from astai.career_guide import KIND as CAREER, generate, read_saved
from astai.chart_explorer import diagrams
from astai.engine import calculate_chart
from astai.engine.astronomy import zodiac_point
from astai.engine.nakshatra import sub_lords
from astai.evidence import ChartSnapshot, ProductBirthData, project_snapshot
from astai.guide_pdf import report_pdf
from astai.kp import kp_tables
from astai.life_pdf import life_pdf
from astai.life_report import KIND as LIFE, generate_life, read_saved_life
from astai.presentation import natal_positions, planetary_position_rows
from astai.private_store import JobSpec, PrivateStore, ReportBody, new_owner_key


@lru_cache
def pune():
    birth = ProductBirthData(
        name="Pilot PDF",
        place_name="Pune, Maharashtra, India",
        date_of_birth="2000-02-29",
        time_of_birth="00:00:01",
        latitude=18.5204,
        longitude=73.8567,
        timezone="Asia/Kolkata",
        ephemeris_policy="allow_moshier",
        include_outer_planets=True,
    )
    return project_snapshot(
        calculate_chart(birth), datetime(2026, 12, 1, tzinfo=timezone.utc), "city_reference"
    )


def test_angular_subdivisions_use_unrounded_longitude_and_full_parent_span():
    # K.P. Part III, Ashwini: Ketu sub 0°–0°46′40″, then Venus until 3°.
    # Its first sub-sub ends exactly at 7/120 of 0°46′40″.
    for edge, before, after in (
        (49 / 1080, ("Ketu", "Ketu"), ("Ketu", "Venus")),
        (7 / 9, ("Ketu", "Mercury"), ("Venus", "Venus")),
        (3.0, ("Venus", "Ketu"), ("Sun", "Sun")),
        (40.0, ("Venus", "Ketu"), ("Moon", "Moon")),
    ):
        assert sub_lords(nextafter(edge, -inf)) == before
        assert sub_lords(edge) == sub_lords(nextafter(edge, inf)) == after
    assert sub_lords(0) == sub_lords(360) == ("Ketu", "Ketu")
    assert sub_lords(nextafter(360.0, 0)) == ("Saturn", "Jupiter")
    assert sub_lords(nextafter(0.0, -inf)) == ("Saturn", "Jupiter")
    # Krittika's Rahu sub crosses Aries/Taurus; its sub-sub does not restart at 30°.
    assert {sub_lords(x) for x in (29.999, 30, 30.001)} == {("Rahu", "Saturn")}
    assert zodiac_point(40).nakshatra_lord == "Moon" and zodiac_point(40).pada == 1


def test_every_sub_sub_boundary_against_rational_vimshottari_spans():
    cycle = [
        ("Ketu", 7),
        ("Venus", 20),
        ("Sun", 6),
        ("Moon", 10),
        ("Mars", 7),
        ("Rahu", 18),
        ("Jupiter", 16),
        ("Saturn", 19),
        ("Mercury", 17),
    ]
    start = Fraction(0)
    previous = ("Saturn", "Jupiter")
    for star in range(27):
        for sub in range(star, star + 9):
            lord, years = cycle[sub % 9]
            span = Fraction(40, 3) * Fraction(years, 120)
            for child in range(sub, sub + 9):
                child_lord, child_years = cycle[child % 9]
                edge = float(start)
                assert sub_lords(nextafter(edge, -inf)) == previous
                assert sub_lords(edge) == (lord, child_lord)
                previous = (lord, child_lord)
                start += span * Fraction(child_years, 120)
    assert start == 360


def with_positions(positions, node_model="mean"):
    chart = pune().chart
    planets = []
    for body, longitude, speed in positions:
        original = next(p for p in chart.planets if p.body == body)
        point = zodiac_point(longitude)
        planets.append(
            original.model_copy(
                update={
                    **point.model_dump(),
                    "dms": point.dms,
                    "speed_longitude": speed,
                    "retrograde": speed < 0,
                }
            )
        )
    return chart.model_copy(
        update={"planets": planets, "input": chart.input.model_copy(update={"node_model": node_model})}
    )


def test_combustion_wrap_limits_and_simultaneous_markers():
    # The Sun at 355° exercises the shorter arc across 0°. Limits are inclusive.
    direct = with_positions(
        [
            ("Sun", 355, 1),
            ("Moon", 7, 1),
            ("Mars", 12, 1),
            ("Mercury", 9, 1),
            ("Venus", 5, 1),
            ("Jupiter", 6, 1),
            ("Saturn", 10, 1),
            ("Uranus", 355, -1),
        ]
    )
    rows = {p.body: p for p in natal_positions(direct)}
    for name, limit in (
        ("Moon", 12),
        ("Mars", 17),
        ("Mercury", 14),
        ("Venus", 10),
        ("Jupiter", 11),
        ("Saturn", 15),
    ):
        assert "C" in rows[name].markers and rows[name].sun_separation == rows[name].combustion_limit == limit
    assert rows["Uranus"].markers == ("R",) and not rows["Sun"].markers and not rows["ASC"].markers
    for venus, mercury, combust in ((3, 7, True), (3.001, 7.001, False)):
        chart = with_positions([("Sun", 355, 1), ("Venus", venus, -1), ("Mercury", mercury, -1)])
        for row in natal_positions(chart)[2:]:
            assert ("C" in row.markers) is combust and "R" in row.markers
    chart = with_positions([("Sun", 150, 1), ("Mercury", 152, -1), ("Venus", 154, -1)])
    rows = {p.body: p for p in natal_positions(chart)}
    assert rows["Mercury"].markers == ("Ex", "R", "C")
    assert rows["Venus"].markers == ("Db", "R", "C")


def test_dignity_ranges_and_node_convention():
    for name, sign_start, limit in (("Moon", 30, 3), ("Mercury", 150, 15)):
        for offset, marked in ((0, True), (limit - 0.0001, True), (limit, False), (limit + 2, False)):
            row = natal_positions(with_positions([(name, sign_start + offset, 1)]))[1]
            assert ("Ex" in row.markers) is marked
    items = [("Sun", 10, 1), ("Rahu", 10, -0.05), ("Ketu", 190, -0.05)]
    for model, expected in (("mean", ()), ("true", ("R",))):
        rows = natal_positions(with_positions(items, model))
        assert rows[1].markers == ("Ex",)
        assert all(p.markers == expected for p in rows[2:])
    assert not natal_positions(with_positions([("Rahu", 10, 0.05)], "true"))[1].markers


def test_positions_chart_and_all_four_downloads():
    snap = pune()
    rows = planetary_position_rows(snap.chart)
    assert len(rows) == len(snap.chart.planets) + 1
    assert list(rows[0])[7:10] == ["Star Lord", "Sub Lord", "Sub Sub Lord"]
    assert [rows[0][k] for k in ("Star Lord", "Sub Lord", "Sub Sub Lord")] == ["Jupiter", "Mars", "Venus"]
    mercury = next(r for r in rows if r["Body"] == "Mercury")
    assert (mercury["Star Lord"], mercury["Sub Lord"], mercury["Sub Sub Lord"]) == ("Rahu", "Mars", "Rahu")
    assert all(r["Sub Lord"] and r["Sub Sub Lord"] for r in rows)
    charts = diagrams(snap.chart)
    assert all(d.planet_markers is None for d in charts if d.code != "D1")
    for render, report in ((report_pdf, generate(snap)), (life_pdf, generate_life(snap))):
        for annex in (True, False):
            pages = PdfReader(BytesIO(render(report, annex_only=annex))).pages
            front = pages[0].extract_text()
            assert "Me(R,C)" in front and "Sa(Db)" in front and "D1 markers" in front
            text = " ".join(" ".join(p.extract_text().split()) for p in pages)
            assert "Planetary positions" in text and "Star Lord Sub Lord Sub Sub Lord" in text
            assert "KP cuspal positions" in text and "KP planetary positions" in text
            assert "Cusp Degree RASH NAK SUB SS" in text and "Planet Degree RASH NAK SUB SS" in text
            assert "Mercury (R, C)" in text and "limit 12°" in text
            table = next(p.extract_text() for p in pages if "Planetary positions" in p.extract_text())
            assert "ASC" in table and "Ketu" in table and "01°07'13.41\"" in table
    partial = snap.model_copy(deep=True)
    partial.omissions["D1"] = next(iter(partial.omissions.values()))
    report = generate(partial)
    assert all(d.code != "D1" for d in report.diagrams)
    assert report.natal_positions == natal_positions(snap.chart)


def test_existing_chart_at_nakshatra_edge_shows_one_consistent_lord_chain():
    old = with_positions([("Sun", 40, 1)])
    old.planets[0] = old.planets[0].model_copy(update={"nakshatra_lord": "Sun", "pada": 4})
    row = planetary_position_rows(old)[1]
    assert (row["Nakshatra"], row["Pada"], row["Star Lord"], row["Sub Lord"], row["Sub Sub Lord"]) == (
        "Rohini",
        1,
        "Moon",
        "Moon",
        "Moon",
    )
    assert old.planets[0].nakshatra_lord == "Sun"


def test_published_pune_guides_and_annexes_share_their_revisions_and_chart():
    examples = Path(__file__).resolve().parents[1] / "docs/examples"
    chart_ids = set()
    for guide, annex, id_label in (("career-guide", "career-annex", "Revision"),
                                   ("life-overview", "life-annex", "Report")):
        revisions = set()
        for name in (guide, annex):
            pages = PdfReader(examples / f"{name}.pdf").pages
            text = " ".join(" ".join(p.extract_text().split()) for p in pages)
            report_ids = re.findall(rf"{id_label} ([0-9a-f]{{32}})(?![0-9a-f])", text)
            source_ids = re.findall(r"Source chart ([0-9a-f]{64})(?![0-9a-f])", text)
            assert report_ids and source_ids, name
            revisions.update(report_ids)
            chart_ids.update(source_ids)
            assert "Pune, Maharashtra, India" in text and "Birth 2000-02-29 00:00:01" in text
            assert "18.520400°" in text and "73.856700°" in text and "backend Moshier" in text
            assert "KP cuspal positions" in text and "KP planetary positions" in text
            assert "D1 · Lagna" in text and "D9 · Navamsha" in text and "D10 · Dashamsha" in text
            assert "kp.sub_lords" not in text and "Saswad" not in text
        assert len(revisions) == 1
    assert len(chart_ids) == 1


def test_streamlit_positions_and_d1_legend(tmp_path, monkeypatch):
    from test_private_library_ui import calculate, start_app

    monkeypatch.setenv("ASTAI_STORE_DIR", str(tmp_path))
    monkeypatch.setenv("ASTAI_EPHE_PATH", "")
    ui = start_app()
    calculate(ui, "Fictional positions preview")
    assert not ui.exception
    frame = next(grid.value for grid in ui.dataframe if "Sub Sub Lord" in grid.value.columns)
    assert list(frame.columns)[7:10] == ["Star Lord", "Sub Lord", "Sub Sub Lord"]
    assert frame.iloc[0]["Body"] == "ASC (Ascendant)"
    mercury = frame[frame["Body"] == "Mercury"].iloc[0]
    assert (mercury["Star Lord"], mercury["Sub Lord"], mercury["Sub Sub Lord"]) == ("Rahu", "Mars", "Rahu")
    html = next(item.value for item in ui.markdown if 'alt="D1 Whole Sign chart' in item.value)
    encoded = re.search(r'data:image/svg\+xml;base64,([^"]+)', html).group(1)
    svg = ElementTree.fromstring(base64.b64decode(encoded, validate=True))
    labels = " ".join(svg.itertext())
    assert "Me(R,C)" in labels and "Sa(Db)" in labels
    assert any("Ex exalted" in cap.value and "C combust" in cap.value for cap in ui.caption)


@pytest.mark.parametrize(
    "kind,key,generate_report,reopen,render",
    [(CAREER, "guide", generate, read_saved, report_pdf),
     (LIFE, "life", generate_life, read_saved_life, life_pdf)],
)
def test_f6_reading_keeps_original_coverage_and_projects_owned_natal_display(
    tmp_path, kind, key, generate_report, reopen, render
):
    fixture = Path(__file__).parent / "fixtures/fictional_pune_f6.json.gz"
    with gzip.open(fixture, "rt", encoding="utf-8") as stream:
        archive = json.load(stream)
    snapshot = ChartSnapshot.model_validate(archive["snapshot"])
    old = archive[key]
    store, owner = PrivateStore(tmp_path), new_owner_key()
    run = store.save(owner, snapshot)
    job = store.create_job(owner, run, JobSpec(kind=kind, model_version="offline",
                           rule_version=old["rule_pack_hash"], template_version=old["template"]))
    revision_id = old["revision_id"]
    store.complete(owner, store.claim(owner, job), ReportBody(sections={key: old}), revision_id=UUID(revision_id))
    before = store.export_report(owner, revision_id, run)
    restored = reopen(store, owner, run, revision_id)
    for field in ("revision_id", "chart_id", "snapshot_id", "created_at", "as_of", "draft", "evidence", "omissions"):
        assert restored.model_dump(mode="json")[field] == old[field]
    assert restored.kp is None
    assert restored.natal_positions == natal_positions(snapshot.chart)
    assert {"D1", "D9", "D10"} <= {chart.code for chart in restored.diagrams}
    for annex in (True, False):
        pages = PdfReader(BytesIO(render(restored, annex_only=annex))).pages
        text = " ".join(" ".join(p.extract_text().split()) for p in pages)
        assert "KP cuspal positions" not in text and "worksheet computed on demand" in text
        assert "D1 · Lagna" in text and "Planetary positions" in text
    owned = store.load(owner, run)
    separate = kp_tables(owned.chart)
    assert separate.chart_id == old["chart_id"] and len(separate.cusps) == len(separate.planets) == 12
    fresh = generate_report(owned)
    assert fresh.kp == separate and fresh.revision_id != revision_id
    if kind == CAREER:
        assert any(item.startswith("kp.sub_lords") for item in restored.omissions)
        assert not any(item.startswith("kp.sub_lords") for item in fresh.omissions)
        assert any(item.startswith("kp.significators") for item in fresh.omissions)
    assert store.load(owner, run).model_dump(mode="json") == archive["snapshot"]
    assert store.export_report(owner, revision_id, run) == before
