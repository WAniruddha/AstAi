from datetime import datetime
import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from astai.api import app


FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "kp_consultation.json").read_text())
ENDPOINT = "/v1/chart/kp/ruling-planets"


@pytest.mark.parametrize("case", FIXTURE["cases"], ids=lambda case: case["name"])
def test_consultation_roles_against_standalone_swetest(case):
    request = {**FIXTURE["settings"], **case["input"]}
    response = TestClient(app).post(ENDPOINT, json=request)
    assert response.status_code == 200, response.text
    sheet = response.json()
    assert [(r["role"], r["planet"]) for r in sheet["roles"]] == list(zip(FIXTURE["role_order"], case["lords"]))
    positions = sheet["positions"]
    assert positions["profile"] == "Swiss Krishnamurti (SIDM_KRISHNAMURTI)"
    moon = next(row for row in positions["planets"] if row["label"] == "Moon")
    expected_moon = case["moon_moshier"] if positions["backend"] == "moshier" else case["moon"]
    for value, expected in [(positions["cusps"][0]["longitude"], case["ascendant"]), (moon["longitude"], expected_moon)]:
        assert value == pytest.approx(expected, abs=0.0001)
    assert abs((datetime.fromisoformat(sheet["sunrise_local"]) - datetime.fromisoformat(case["sunrise"])).total_seconds()) < 3


def test_between_upper_limb_and_centre_preserves_both_weekdays_and_phase():
    request = {**FIXTURE["settings"], **FIXTURE["cases"][0]["input"], "local_datetime": "2025-01-06T07:09:00"}
    sheet = TestClient(app).post(ENDPOINT, json=request).json()
    assert sheet["vedic_vara"] == "Monday" and sheet["daylight_at_sunrise_boundary"] is True
    alternate = sheet["disc_centre"]
    assert (alternate["vedic_vara"], alternate["day_lord"], alternate["daylight"]) == ("Sunday", "Sun", False)
    expected = datetime.fromisoformat(FIXTURE["pune_disc_centre_sunrise"])
    assert abs((datetime.fromisoformat(alternate["sunrise_local"]) - expected).total_seconds()) < 3


def test_ruling_node_links_match_pune_reference_degrees():
    request = {**FIXTURE["settings"], **FIXTURE["cases"][0]["input"]}
    sheet = TestClient(app).post(ENDPOINT, json=request).json()
    assert sheet["disc_centre"] is None
    assert {(r["node"], r["represents"]): r["reasons"] for r in sheet["node_links"]} == {
        ("Rahu", "Jupiter"): ["Sign lord"], ("Rahu", "Saturn"): ["Star lord"],
        ("Ketu", "Sun"): ["Star lord"], ("Ketu", "Jupiter"): ["Aspect 5"],
    }


def test_consultation_explorer_edits_do_not_change_the_natal_chart(tmp_path, monkeypatch):
    import base64
    from io import BytesIO
    from pypdf import PdfReader
    from test_private_library_ui import calculate, click, download, start_app

    monkeypatch.setenv("ASTAI_STORE_DIR", str(tmp_path / "device"))
    ui = start_app()
    calculate(ui, "Fictional ruling planets")
    original = ui.session_state["astai_chart"].model_dump_json()
    assert "Ruling planets" in [tab.label for tab in ui.tabs]

    def input_by_label(widgets, label):
        return next(widget for widget in widgets if widget.label == label)

    clock = "Consultation local date and time"
    button = "Calculate ruling planets"
    label = "Download ruling planets (JSON)"
    input_by_label(ui.text_input, clock).input("2025-01-06T07:00:00").run()
    click(ui, button)
    sheet = download(ui, label)
    assert [role["planet"] for role in sheet["roles"]] == FIXTURE["cases"][0]["lords"]
    markup = next(row.value for row in ui.markdown if "Download ruling planets (PDF)" in row.value)
    pdf = base64.b64decode(markup.split("base64,")[1].split('"')[0])
    extracted = PdfReader(BytesIO(pdf)).pages[0].extract_text()
    assert all(word in extracted for word in ("Consultation", "Moon star lord", "Asia/Kolkata"))
    input_by_label(ui.checkbox, "Use the selected birthplace").uncheck().run()
    input_by_label(ui.number_input, "Consultation latitude").set_value(22.5726)
    input_by_label(ui.number_input, "Consultation longitude").set_value(88.3639).run()
    assert not any(label in row.value for row in ui.markdown)
    click(ui, button)
    assert [r["planet"] for r in download(ui, label)["roles"]] == FIXTURE["cases"][1]["lords"]
    input_by_label(ui.text_input, clock).input("not a date").run()
    assert not any(label in row.value for row in ui.markdown)
    assert ui.session_state["astai_chart"].model_dump_json() == original
    assert not (tmp_path / "device").exists()


def test_consultation_discloses_a_change_of_star_from_lahiri():
    # swetest 6 Jan, 02:01:50 UT in Pune: 266.6172289° (-sid1) and 266.7140812° (-sid5).
    request = {**FIXTURE["settings"], **FIXTURE["cases"][0]["input"], "local_datetime": "2025-01-06T07:31:50"}
    sheet = TestClient(app).post(ENDPOINT, json=request).json()
    changes = {(d["point"], d["field"]): (d["lahiri"], d["krishnamurti"]) for d in sheet["profile_differences"]}
    assert changes["Lagna", "Star lord"] == ("Venus", "Sun")
    assert changes["Lagna", "Sub lord"] == ("Ketu", "Sun")


def test_consultation_validates_zone_coordinates_and_strict_files(tmp_path, monkeypatch):
    client = TestClient(app)
    request = {**FIXTURE["settings"], **FIXTURE["cases"][0]["input"]}
    for bad in ({"local_datetime": "2025-01-06T07:00:00Z"}, {"timezone": "Unknown/City"}, {"latitude": 91},
                {"timezone": "America/New_York", "local_datetime": "2025-11-02T01:30:00"},
                {"timezone": "America/New_York", "local_datetime": "2025-03-09T02:30:00"}):
        assert client.post(ENDPOINT, json={**request, **bad}).status_code == 422
    assert client.post(ENDPOINT, json={k: v for k, v in request.items() if k != "longitude"}).status_code == 422
    monkeypatch.setenv("ASTAI_EPHE_PATH", str(tmp_path))
    monkeypatch.setenv("SE_EPHE_PATH", str(tmp_path))
    assert client.post(ENDPOINT, json={**request, "ephemeris_policy": "strict_swiss"}).status_code == 503


def test_native_kp_and_natal_profiles_replay_concurrently(pune_archive):
    from concurrent.futures import ThreadPoolExecutor
    from astai.engine import calculate_chart
    from astai.kp import kp_tables
    from astai.kp_consultation import ruling_planets
    from astai.models import BirthData

    birth = BirthData.model_validate(pune_archive["snapshot"]["chart"]["input"])

    def run(profile):
        chart = calculate_chart(birth)
        if profile == "consultation":
            return ruling_planets(chart).model_dump_json()
        if profile == "KP New":
            return kp_tables(chart).model_dump_json()
        return chart.model_dump_json()

    profiles = ["Lahiri", "consultation", "KP New", "consultation"]
    expected = [run(profile) for profile in profiles]
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(run, profiles * 2)) == expected * 2
