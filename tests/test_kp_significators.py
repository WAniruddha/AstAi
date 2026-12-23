import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import time
from io import BytesIO
import json
from math import inf, nextafter
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from astai.api import app
from astai.engine import calculate_chart
from astai.engine.constants import SIGNS, VEDIC_BODIES
from astai.kp import kp_row, kp_tables
from astai.kp_significators import KPSignificators, four_levels, kp_significators
from astai.models import BirthData, ChartResponse


FIXTURES = Path(__file__).parent / "fixtures"


def test_each_published_planet_and_house_level_at_printed_angles():
    sample = json.loads((FIXTURES / "kp_four_level_sample.json").read_text())

    def printed_row(label, measurement):
        sign, dms = measurement
        degree, minute, second = map(int, dms.split(":"))
        longitude = SIGNS.index(sign) * 30 + (degree * 3600 + minute * 60 + second) / 3600
        return kp_row(label, longitude, "Printed sidereal degree in sign")

    cusps = tuple(printed_row(i, angle) for i, angle in enumerate(sample["cusps"], 1))
    positions = tuple(printed_row(name, angle) for name, angle in sample["planet_positions"].items())
    houses, planets = four_levels(cusps[::-1], positions[::-1])
    assert {p.planet: [p.star_lord_occupies, p.occupies, list(p.star_lord_owns), list(p.owns)]
            for p in planets} == sample["planet_levels"]
    assert {str(h.house): [list(h.in_occupant_stars), list(h.occupants), list(h.in_owner_star), h.owner]
            for h in houses} == sample["house_levels"]


def test_saswad_summaries_match_both_tables_on_page_44(private_reference):
    reference = json.loads((FIXTURES / "astrosage_kp_saswad_2000.json").read_text())
    response = TestClient(app).post("/v1/chart/kp/significators",
                                    json={**reference["birth"], "ephemeris_policy": "allow_moshier"})
    assert response.status_code == 200
    sheet = KPSignificators.model_validate(response.json())
    assert sheet.omission is None
    assert {str(h.house): list(h.planets) for h in sheet.houses} == reference["significators_of_houses"]
    assert {p.planet: list(p.houses) for p in sheet.planets} == reference["planet_signification"]


def test_exact_and_neighboring_cusp_longitudes_including_zero():
    cusps = tuple(kp_row(i + 1, 330 + i * 30, "") for i in range(12))
    degrees = [0, nextafter(0, -inf), nextafter(0, inf), nextafter(30, 0), 30, 60, 70, 80, 260]
    rows = tuple(kp_row(p, deg, "") for p, deg in zip(VEDIC_BODIES, degrees, strict=True))
    _, planets = four_levels(cusps, rows)
    assert rows[0].degree == rows[1].degree == rows[2].degree
    assert rows[3].degree == rows[4].degree
    assert [p.occupies for p in planets[:5]] == [2, 1, 2, 2, 3]


def test_own_star_marker_excludes_other_grahas_in_any_star_of_that_lord():
    cusps = tuple(kp_row(i + 1, i * 30, "") for i in range(12))
    rows = [kp_row(name, 28 if name == "Sun" else 5, "") for name in (*VEDIC_BODIES, "Pluto")]
    rows[-1] = kp_row("Pluto", 148, "")
    _, planets = four_levels(cusps, tuple(rows))
    assert [p.planet for p in planets if p.self_significator] == ["Sun"]
    rows[1] = kp_row("Moon", 148, "")
    _, planets = four_levels(cusps, tuple(rows))
    assert not any(p.self_significator for p in planets)


@pytest.mark.parametrize("sample", json.loads((FIXTURES / "kp_node_examples.json").read_text())["examples"],
                         ids=["Pune", "Lucknow"])
def test_published_node_representatives(sample):
    client = TestClient(app)
    birth = {**sample["birth"], "ephemeris_policy": "allow_moshier", "include_outer_planets": True}
    response = client.post("/v1/chart/kp/significators", json=birth)
    assert response.status_code == 200
    sheet = KPSignificators.model_validate(response.json())
    assert sheet.positions.model_dump(mode="json") == client.post("/v1/chart/kp", json=birth).json()
    links = {node: {link.represents: list(link.reasons) for link in sheet.node_links if link.node == node}
             for node in ("Rahu", "Ketu")}
    assert links == sample["links"]
    planets = {p.planet: p for p in sheet.planets}
    for link in sheet.node_links:
        assert link.occupies == planets[link.represents].occupies and link.owns == planets[link.represents].owns
    assert len(sheet.positions.planets) == 12
    nine = client.post("/v1/chart/kp/significators", json={**birth, "include_outer_planets": False}).json()
    assert len(nine["positions"]["planets"]) == 9
    assert nine["houses"] == response.json()["houses"] and nine["node_links"] == response.json()["node_links"]


def test_concurrent_kp_and_lahiri_calculations_replay_each_birth(pune_archive):
    birth = BirthData(**{**pune_archive["snapshot"]["chart"]["input"], "ephemeris_policy": "allow_moshier"})
    other = birth.model_copy(update={"node_model": "true", "time_of_birth": time(13, 37)})
    jobs = [(birth, "KP"), (other, "Lahiri"), (other, "KP"), (birth, "Lahiri")]

    def run(job):
        inputs, framework = job
        chart = calculate_chart(inputs)
        if framework == "Lahiri":
            return chart.model_dump_json()
        return kp_significators(kp_tables(chart)).model_dump_json()

    expected = [run(job) for job in jobs]
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(run, jobs * 2)) == expected * 2
    request = birth.model_dump(mode="json", exclude={"latitude"})
    assert TestClient(app).post("/v1/chart/kp/significators", json=request).status_code == 422


def test_conjunction_orb_is_inclusive_and_wraps_at_aries(pune_archive):
    tables = kp_tables(ChartResponse.model_validate(pune_archive["snapshot"]["chart"]))
    for rahu, sun, included in [(0, 10 / 3, True), (0, nextafter(10 / 3, inf), False), (359, 1, True)]:
        degrees = {"Rahu": rahu, "Sun": sun}
        rows = tuple(kp_row(p.label, degrees.get(p.label, p.longitude), p.source) for p in tables.planets)
        sheet = kp_significators(tables.model_copy(update={"planets": rows}))
        assert any(link.node == "Rahu" and link.represents == "Sun" and "Conjunction" in link.reasons
                   for link in sheet.node_links) is included


def test_missing_audit_and_invalid_cusp_circuit_withhold_all_direct_levels(pune_archive):
    chart = ChartResponse.model_validate(pune_archive["snapshot"]["chart"])
    for code in ("ASTRONOMY_COMPUTED", "SIDEREAL_STANDARD"):
        missing = chart.model_copy(update={"audit": [a for a in chart.audit if a.code != code]})
        sheet = kp_significators(kp_tables(missing))
        assert sheet.omission and not (sheet.houses or sheet.planets or sheet.node_links)
    tables = kp_tables(chart)
    cusps = list(tables.cusps)
    cusps[0] = kp_row(1, cusps[1].longitude, "")
    assert "circuit" in kp_significators(tables.model_copy(update={"cusps": tuple(cusps)})).omission


def test_explorer_displays_and_downloads_the_same_calculation(tmp_path, monkeypatch):
    from test_private_library_ui import calculate, download, start_app

    monkeypatch.setenv("ASTAI_STORE_DIR", str(tmp_path))
    ui = start_app()
    calculate(ui, "Fictional KP review")
    assert "Significators" in [tab.label for tab in ui.tabs]
    sheet = KPSignificators.model_validate(download(ui, "Download KP significators (JSON)"))
    expected = kp_significators(kp_tables(ui.session_state["astai_chart"]))
    assert sheet == expected
    for rows in (sheet.houses, sheet.planets, sheet.node_links):
        frame = next(x.value for x in ui.dataframe if list(x.value.columns) == list(rows[0].columns()))
        assert frame.to_dict("records") == [row.columns() for row in rows]
    link = next(x.value for x in ui.markdown if "Download KP significators (PDF)" in x.value)
    pages = PdfReader(BytesIO(base64.b64decode(link.split("base64,")[1].split('"')[0]))).pages
    assert len(pages) == 2
    assert all(sheet.positions.chart_id in page.extract_text() for page in pages)
    assert "Planet signification" in pages[0].extract_text()
    assert "Rahu and Ketu representatives" in pages[1].extract_text()
    ui.time_input[0].set_value(time(3, 0)).run()
    assert not any("Download KP significators" in link.value for link in ui.markdown)
