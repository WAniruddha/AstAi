from datetime import datetime, timedelta
from math import nextafter

import pytest
from fastapi.testclient import TestClient

from astai.api import app
from astai.engine import calculate_chart
from astai.engine.vargas import calculate_core_vargas
from astai.evidence import ProductBirthData, project_snapshot

CLIENT = TestClient(app)
BIRTH = {
    "name": "Pilot A", "date_of_birth": "2000-02-29", "time_of_birth": "00:00:01",
    "place_name": "Pune", "latitude": 18.5204, "longitude": 73.8567,
    "timezone": "Asia/Kolkata", "ephemeris_policy": "allow_moshier",
}
AS_OF = "2026-12-01T00:00:00Z"


def request_snapshot(birth=BIRTH, as_of=AS_OF):
    return CLIENT.post("/v1/chart/snapshot", json={"birth": birth, "as_of": as_of})


def test_strict_mode_refuses_chart_and_reports_when_ephemeris_files_are_missing(tmp_path, monkeypatch):
    monkeypatch.setenv("SE_EPHE_PATH", str(tmp_path))
    monkeypatch.setenv("ASTAI_EPHE_PATH", str(tmp_path))
    birth = {**BIRTH, "ephemeris_policy": "strict_swiss"}
    request = {"birth": birth, "as_of": AS_OF}
    for route in ("/v1/chart/calculate", "/v1/chart/snapshot", "/v1/career/guide", "/v1/life/overview"):
        response = CLIENT.post(route, json=birth if route.endswith("/calculate") else request)
        assert response.status_code == 503
        assert "Strict ephemeris" in response.json()["detail"]
    permitted = request_snapshot()
    assert permitted.status_code == 200
    assert permitted.json()["chart"]["metadata"]["actual_ephemeris_backend"] == "moshier"


def test_snapshot_requires_a_display_name_without_changing_legacy_calculation():
    birth = BIRTH.copy()
    del birth["name"]
    del birth["place_name"]
    response = CLIENT.post("/v1/chart/calculate", json=birth)
    assert response.status_code == 200
    assert response.json()["input"]["name"] is None
    assert "facts" not in response.json()
    assert request_snapshot(birth).status_code == 422


@pytest.mark.parametrize("key,value", [
    ("name", " \t"), ("place_name", " "), ("date_of_birth", None), ("time_of_birth", None),
])
def test_incomplete_product_intake_is_rejected(key, value):
    assert request_snapshot({**BIRTH, key: value}).status_code == 422


def test_as_of_requires_an_offset():
    assert request_snapshot(as_of="2026-12-01T00:00:00").status_code == 422


def test_api_snapshot_replays_and_sources_resolve():
    first = request_snapshot()
    assert first.status_code == 200
    snapshot = first.json()
    assert request_snapshot(as_of="2026-12-01T05:30:00+05:30").json() == snapshot
    chart = CLIENT.post("/v1/chart/calculate", json=BIRTH).json()
    assert snapshot["chart"] == chart
    assert snapshot["schema_version"] == "career-chart.v1"
    assert snapshot["coordinate_source"] == "caller_supplied"
    assert snapshot["omissions"]["kp.significators"]["status"] == "O"
    audit_codes = {row["code"] for row in chart["audit"]}
    for fact in snapshot["facts"].values():
        assert fact["status"] == "C"
        assert fact["audit_code"] in audit_codes
        for pointer in fact["sources"]:
            value = chart
            for key in pointer.removeprefix("/").split("/"):
                value = value[int(key) if isinstance(value, list) else key]
    edited = request_snapshot({**BIRTH, "time_of_birth": "00:01:01"}).json()
    assert edited["chart_id"] != snapshot["chart_id"]
    assert edited["snapshot_id"] != snapshot["snapshot_id"]


def test_stage_report_d10_and_k1_house_lords(private_reference):
    # User's S0-S4 PDF pp. 1, 6 and 8. Compare matching Whole Sign tables.
    birth = {**BIRTH, "place_name": "Saswad", "date_of_birth": "2000-08-27",
             "time_of_birth": "13:37:00", "latitude": 18.3433, "longitude": 74.0310}
    facts = request_snapshot(birth).json()["facts"]
    assert facts["D1.H10"]["value"]["lord"] == "Sun"
    assert facts["D10.H1"]["value"] == {"sign": "Aquarius", "lord": "Saturn", "occupants": []}
    assert facts["D10.H6"]["value"] == {"sign": "Cancer", "lord": "Moon", "occupants": []}
    assert facts["D10.H10"]["value"] == {"sign": "Scorpio", "lord": "Mars", "occupants": ["Sun"]}
    assert facts["D9.Moon.placement"]["value"]["sign"] == "Libra"
    # Rounded reference vs local ephemeris, two arcseconds tolerance.
    assert facts["D10.Sun.part_arc"]["value"] * 3600 == pytest.approx(5372, abs=2)


@pytest.mark.parametrize("longitude,sign,arc", [
    (5 + 19/60 + 11/3600, "Taurus", 2 + 19/60 + 11/3600),  # V3.1 X4
    (nextafter(3.0, 0.0), "Aries", nextafter(3.0, 0.0)),
    (3.0, "Taurus", 0.0),
    (nextafter(3.0, 4.0), "Taurus", nextafter(3.0, 4.0) - 3),
    (30.0, "Capricorn", 0.0),
])
def test_within_part_arcs_and_half_open_edges(longitude, sign, arc):
    chart = calculate_chart(ProductBirthData(**BIRTH))
    sun = next(p for p in chart.planets if p.body == "Sun")
    sun.longitude_sidereal = longitude
    chart.ascendant.longitude_sidereal = longitude
    chart.vargas = calculate_core_vargas(chart.ascendant, chart.planets)
    snapshot = project_snapshot(chart, datetime.fromisoformat(AS_OF))
    assert snapshot.facts["D10.Sun.placement"].value.sign == sign
    for body in ("Sun", "ASC"):
        value = snapshot.facts[f"D10.{body}.part_arc"].value
        assert value == pytest.approx(arc, rel=0, abs=1e-15)
        assert 0 <= value < 3
    row = next(v for v in chart.vargas if v.varga == "D10").placements[0]
    assert row.varga_degree == pytest.approx(arc * 10)


def test_api_switches_all_three_levels_at_md_boundary():
    first = request_snapshot().json()
    edge = datetime.fromisoformat(first["chart"]["vimshottari"]["mahadashas"][0]["end"])
    before = request_snapshot(as_of=(edge - timedelta(microseconds=1)).isoformat()).json()
    at_edge = request_snapshot(as_of=edge.isoformat()).json()
    assert first["chart_id"] == before["chart_id"] == at_edge["chart_id"]
    assert before["snapshot_id"] != at_edge["snapshot_id"]
    for level in ("MD", "AD", "PD"):
        key = f"vimshottari.{level}"
        assert before["facts"][key]["value"]["end"] == edge.isoformat()
        assert at_edge["facts"][key]["value"]["start"] == edge.isoformat()
        # The birth MD for this case is Ketu. The next MD starts Ve/Ve/Ve.
        assert at_edge["facts"][key]["value"]["lord"] == "Venus"
    for outside in ("1900-01-01T00:00:00Z", first["chart"]["vimshottari"]["coverage_end"]):
        result = request_snapshot(as_of=outside).json()
        assert result["omissions"]["vimshottari.MD_AD_PD"]["status"] == "O"
        assert not any(k.startswith("vimshottari.") for k in result["facts"])


def test_seeded_projection_covers_all_sign_lords_and_preserves_invariants():
    from synthetic.chart_inputs import chart_requests

    # Independent transcriptions of the twelve K1 lord assignments by lord.
    ruled_signs = {
        "Mars": {"Aries", "Scorpio"}, "Venus": {"Taurus", "Libra"},
        "Mercury": {"Gemini", "Virgo"}, "Moon": {"Cancer"}, "Sun": {"Leo"},
        "Jupiter": {"Sagittarius", "Pisces"}, "Saturn": {"Capricorn", "Aquarius"},
    }
    seen = set()
    first_run = list(chart_requests())
    assert first_run == list(chart_requests())
    for request in first_run:
        chart = calculate_chart(ProductBirthData(**request["birth"]))
        result = project_snapshot(chart, datetime.fromisoformat(request["as_of"]))
        for key in ("D1.H10", "D10.H1", "D10.H6", "D10.H10"):
            house = result.facts[key].value
            assert house.sign in ruled_signs[house.lord]
            seen.add(house.sign)
        assert sum(f.value for k, f in result.facts.items() if k.startswith("D1.SAV.")) == 337
        assert result.facts["vimshottari.PD"].value.parent_path == [
            result.facts["vimshottari.MD"].value.lord, result.facts["vimshottari.AD"].value.lord,
        ]
    assert len(seen) == 12


def test_changing_alias_preserves_astronomical_evidence():
    first = request_snapshot().json()
    renamed = request_snapshot({**BIRTH, "name": "Pilot B"}).json()
    assert first["facts"] == renamed["facts"]
    assert first["chart_id"] != renamed["chart_id"]


def test_missing_optional_chart_is_reported_and_its_facts_are_excluded():
    chart = calculate_chart(ProductBirthData(**BIRTH))
    chart.vargas = [v for v in chart.vargas if v.varga != "D10"]
    # A partial older snapshot has no matching divisional data in either view.
    chart.shodashavarga = [v for v in chart.shodashavarga if v.varga != "D10"]
    result = project_snapshot(chart, datetime.fromisoformat(AS_OF))
    assert result.omissions["D10.placements"].status == "O"
    assert not any(key.startswith("D10.") for key in result.facts)
    assert "D9.Moon.placement" in result.facts
