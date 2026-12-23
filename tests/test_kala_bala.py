from datetime import datetime
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from astai.api import app


PUNE = {"name": "Fictional Pune", "place_name": "Pune", "date_of_birth": "2025-01-06",
        "time_of_birth": "07:00:00", "timezone": "Asia/Kolkata", "latitude": 18.5204, "longitude": 73.8567,
        "ephemeris_policy": "allow_moshier"}


def test_natal_response_records_temporal_strength_in_virupas():
    result = TestClient(app).post("/v1/chart/calculate", json=PUNE)
    assert result.status_code == 200, result.text
    chart = result.json()
    sheet = chart["kala_bala"]
    assert sheet["method"] == "kala_v31_solar_ingress_v1" and sheet["unit"] == "virupa"
    rows = {row["planet"]: row for row in sheet["rows"]}
    assert set(rows) == {"Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"}
    # 01:30 UT + 73.8567° east / 15 gives 06:25:25.608 local mean solar time.
    assert rows["Sun"]["natonnata"] == pytest.approx(32.1189)
    assert rows["Moon"]["natonnata"] == pytest.approx(27.8811)
    assert rows["Mercury"]["natonnata"] == 60
    assert any(a["code"] == "KALA_BALA" for a in chart["audit"])


def test_kala_values_against_the_standalone_pune_ephemeris_worksheet():
    ref = json.loads((Path(__file__).parent / "fixtures/kala_fictional_pune.json").read_text())
    chart = TestClient(app).post("/v1/chart/calculate", json=ref["birth"]).json()
    target = ref[chart["metadata"]["actual_ephemeris_backend"]]
    sheet = chart["kala_bala"]
    for row in sheet["rows"]:
        assert [row[item] for item in ref["columns"]] == pytest.approx(target["rows"][row["planet"]], abs=0.00001)
    solar = sheet["solar"]
    assert (solar["phase"], solar["vara_lord"], solar["third"], solar["hora_number"]) == ("Night", "Sun", 3, 24)
    for stamp, expected in [(solar["sunrise"], ref["previous_rise_ut"]),
                            (solar["interval_start"], ref["night_start_ut"]), (solar["interval_end"], ref["night_end_ut"]),
                            (sheet["month_ingress"]["local_time"], target["month_ingress_ut"]),
                            (sheet["year_ingress"]["local_time"], target["year_ingress_ut"])]:
        assert abs((datetime.fromisoformat(stamp) - datetime.fromisoformat(expected)).total_seconds()) < 1
    assert not sheet["warnings"] and not sheet["war_pairs"]


def test_reopening_an_older_chart_preserves_its_original_bytes_and_identifier(pune_archive):
    from astai.evidence import chart_identifier
    from astai.models import ChartResponse

    original = pune_archive["snapshot"]
    archived = ChartResponse.model_validate(original["chart"])
    assert archived.kala_bala is None
    assert archived.model_dump(mode="json") == original["chart"]
    assert chart_identifier(archived) == original["chart_id"]


def test_open_tab_keeps_its_earlier_chart_until_recalculation(tmp_path, monkeypatch, pune_archive):
    from pydantic import create_model
    from astai.models import ChartResponse
    from test_private_library_ui import calculate, click, download, start_app

    monkeypatch.setenv("ASTAI_STORE_DIR", str(tmp_path / "device"))
    snapshot = pune_archive["snapshot"]
    payload = snapshot["chart"]
    # A tab open during an update still holds an instance of the previous model class.
    previous_chart = create_model("PreviousChartResponse", **{
        name: (ChartResponse.model_fields[name].annotation, ...) for name in payload
    })
    ui = start_app()
    calculate(ui, payload["input"]["name"])
    ui.session_state["astai_chart"] = previous_chart.model_validate(payload)
    ui.run()

    assert not ui.exception
    assert ui.session_state["astai_chart"].model_dump(mode="json") == payload
    assert download(ui, "Download KP tables (JSON)")["chart_id"] == snapshot["chart_id"]
    assert "Kala Bala" not in [tab.label for tab in ui.tabs]
    click(ui, "Recalculate Kundali")
    assert download(ui, "Download Kala Bala worksheet (JSON)")["chart_id"] != snapshot["chart_id"]


def test_active_planetary_war_retains_the_subtotal_and_identifies_only_the_affected_planets():
    # swetest -b21.12.2020 -ut12:00 -p56 -fPl, Jupiter 300.4279316°, Saturn 300.4575118°.
    request = {**PUNE, "date_of_birth": "2020-12-21", "time_of_birth": "17:30:00", "include_outer_planets": True}
    chart = TestClient(app).post("/v1/chart/calculate", json=request).json()
    sheet = chart["kala_bala"]
    assert [(p["planets"], p["separation_degrees"]) for p in sheet["war_pairs"]] == [
        (["Jupiter", "Saturn"], pytest.approx(0.02958, abs=0.00001))]
    withheld = [row["planet"] for row in sheet["rows"] if row["total_virupas"] is None]
    assert withheld == ["Jupiter", "Saturn"]
    for row in sheet["rows"]:
        assert row["yuddha"] == 0 and row["before_yuddha_virupas"] > 0
    assert any(a["code"] == "KALA_BALA_LIMIT" for a in chart["audit"])


def test_saswad_vendor_discrepancies_are_visible_under_the_named_profile(private_reference):
    fixtures = Path(__file__).parent / "fixtures"
    sample = json.loads((fixtures / "kala_astrosage_saswad.json").read_text())
    birth = json.loads((fixtures / "astrosage_saswad_2000.json").read_text())["birth_data"]
    request = {**PUNE, "latitude": birth["latitude_degrees"], "longitude": birth["longitude_degrees"],
               "time_of_birth": birth["time"], "date_of_birth": birth["date"]}
    sheet = TestClient(app).post("/v1/chart/calculate", json=request).json()["kala_bala"]
    assert [r["planet"] for r in sheet["rows"]] == sample["planets"]
    matches = {term: sum(abs(row[term] - printed) <= 0.01 for row, printed in zip(sheet["rows"], values, strict=True))
               for term, values in sample["printed_virupas"].items()}
    assert matches == {"natonnata": 1, "paksha": 6, "tribhaga": 7, "abda": 5, "masa": 5, "vara": 7,
                       "hora": 5, "ayana": 0, "yuddha": 7, "total_virupas": 0}


def test_exact_solar_thirds_horas_and_sunrise_use_elapsed_time_across_clock_changes():
    from datetime import timedelta, timezone
    from zoneinfo import ZoneInfo
    from astai.engine.kala_bala import solar_period
    from astai.kala_notes import reading_notes

    ny = ZoneInfo("America/New_York")
    # Fictional sunrise/set at controlled instants across the fall-back transition.
    events = [(datetime(2025, 11, 1, 7, tzinfo=ny), "Day"), (datetime(2025, 11, 1, 18, tzinfo=ny), "Night"),
              (datetime(2025, 11, 2, 5, tzinfo=ny), "Day"), (datetime(2025, 11, 2, 17, tzinfo=ny), "Night")]
    for stamp, phase, third, lord in [
        ("2025-11-01T21:59:59.999999-04:00","Night",1,"Moon"),
        ("2025-11-01T22:00:00-04:00","Night",2,"Venus"),
        ("2025-11-02T01:00:00-05:00","Night",3,"Mars"),
        ("2025-11-02T05:00:00-05:00","Day",1,"Mercury"),
        ("2025-11-02T09:00:00-05:00","Day",2,"Sun"),
        ("2025-11-02T13:00:00-05:00","Day",3,"Saturn"),
    ]:
        value = solar_period(datetime.fromisoformat(stamp), events)
        assert (value.phase,value.third,value.third_lord) == (phase,third,lord)
    reset = events[2][0].astimezone(timezone.utc)
    before = solar_period(reset - timedelta(microseconds=1), events)
    at = solar_period(reset, events)
    assert (before.vara_lord, before.hora_number, at.vara_lord, at.hora_number) == ("Saturn",23,"Sun",1)
    assert solar_period(reset + timedelta(hours=1), events).hora_lord == "Venus"
    for offset in ("-04:00", "-05:00"):
        period = solar_period(datetime.fromisoformat("2025-11-02T01:30:00" + offset), events)
        assert "This hour began at 2025-11-02 01:00:00" + offset in reading_notes(period, ny.key)["chart_hora"]


def test_graha_war_checks_the_shorter_unrounded_arc_and_all_participants():
    from math import inf, nextafter
    from astai.engine.kala_bala import planetary_wars

    longitudes = {"Mars":0, "Venus":1, "Saturn":359.5, "Jupiter":100, "Mercury":210}
    assert [p.planets for p in planetary_wars(longitudes)] == [("Mars","Saturn")]
    longitudes["Venus"] = nextafter(1, -inf)
    assert [p.planets for p in planetary_wars(longitudes)] == [("Mars","Venus"), ("Mars","Saturn")]
    longitudes.update(Venus=0, Jupiter=0)
    assert len(planetary_wars(longitudes)) == 6


def test_upper_limb_and_disc_centre_between_the_two_pune_sunrises():
    sheet = TestClient(app).post("/v1/chart/calculate", json={**PUNE, "time_of_birth": "07:09:00"}).json()["kala_bala"]
    assert (sheet["solar"]["phase"], sheet["solar"]["vara_lord"], sheet["solar"]["hora_number"]) == ("Day","Moon",1)
    assert (sheet["disc_centre"]["phase"], sheet["disc_centre"]["vara_lord"]) == ("Night","Sun")
    assert sheet["disc_centre"]["third_lord"] == "Mars"


def test_aries_ingress_switches_month_and_year_and_uses_local_ingress_weekday():
    # swetest independently brackets ingress at 15:34:23 UT, 13 April (Sunday 14 April in Tokyo).
    client = TestClient(app)
    birth = {**PUNE, "date_of_birth":"2024-04-14","timezone":"Asia/Tokyo","longitude":139.6503,"latitude":35.6762}
    earlier, later = [client.post("/v1/chart/calculate",json={**birth,"time_of_birth":clock}).json()["kala_bala"]
                      for clock in ("00:34:21", "00:34:26")]
    assert earlier["month_ingress"]["sign"] == "Pisces"
    assert datetime.fromisoformat(earlier["year_ingress"]["local_time"]).year == 2023
    assert later["year_ingress"] == later["month_ingress"]
    assert later["year_ingress"]["sign"] == "Aries" and later["year_ingress"]["weekday_lord"] == "Sun"
    after = {r["planet"]: r for r in later["rows"]}
    assert (after["Sun"]["masa"], after["Sun"]["abda"]) == (30, 15)


def test_profiles_and_concurrent_kp_queries_replay_the_same_strength():
    from concurrent.futures import ThreadPoolExecutor
    from astai.engine import calculate_chart
    from astai.kp import krishnamurti_tables
    from astai.models import BirthData

    base = BirthData.model_validate(PUNE)
    def run(which):
        chart = calculate_chart(base if which == 0 else base.model_copy(update={
            "varga_profile":"astrosage_reference_compat_v1","node_model":"true","include_outer_planets":True}))
        if which:
            krishnamurti_tables(chart)
        return chart.kala_bala.model_dump_json()
    expected = run(0)
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(run, [0, 1, 1, 0]*2)) == [expected]*8


def test_kala_explorer_displays_the_selected_chart_and_matches_its_download(tmp_path, monkeypatch):
    from datetime import time
    from test_private_library_ui import calculate, download, start_app

    monkeypatch.setenv("ASTAI_STORE_DIR", str(tmp_path / "device"))
    ui = start_app()
    calculate(ui, "Fictional Kala review")
    assert "Kala Bala" in [tab.label for tab in ui.tabs]
    worksheet = download(ui, "Download Kala Bala worksheet (JSON)")
    chart = ui.session_state["astai_chart"]
    assert worksheet["kala_bala"] == chart.kala_bala.model_dump(mode="json")
    assert worksheet["backend"] == chart.metadata.actual_ephemeris_backend
    table = next(item.value for item in ui.dataframe if "Kala Bala (virupas)" in item.value.columns)
    assert list(table.columns[1:]) == [r.planet for r in chart.kala_bala.rows]
    totals = table[table["Kala Bala (virupas)"] == "Total Kala Bala"].iloc[0]
    assert all(totals[r.planet] == pytest.approx(r.total_virupas) for r in chart.kala_bala.rows if r.total_virupas is not None)
    ui.time_input[0].set_value(time(2, 0)).run()
    assert not any("Download Kala Bala worksheet" in row.value for row in ui.markdown)


def test_astrologer_can_read_and_export_chart_guidance_and_the_separate_reference(tmp_path, monkeypatch):
    import base64
    from io import BytesIO
    from pypdf import PdfReader
    from test_private_library_ui import calculate, download, start_app

    monkeypatch.setenv("ASTAI_STORE_DIR", str(tmp_path / "device"))
    ui = start_app()
    calculate(ui, "Fictional worksheet reader")
    worksheet = download(ui, "Download Kala Bala worksheet (JSON)")
    notes = worksheet["reading_notes"]
    solar = worksheet["kala_bala"]["solar"]
    assert f"Hora {solar['hora_number']}" in notes["chart_hora"]
    assert f"{solar['hora_lord']} receives 60 virupas" in notes["chart_hora"]
    assert any(notes["chart_hora"] in item.value for item in ui.markdown)
    checks = next(e for e in ui.expander if e.label == "Compare with another worksheet")
    reference = next(e for e in ui.expander if e.label == "Worked example · Saswad and AstroSage")
    steps = " ".join(item.value for item in checks.markdown)
    example = " ".join(item.value for item in reference.markdown)
    assert "hour boundaries" in steps and "second chart" in steps
    assert "43 of 70" in example and "18 of the 20" in example and "4.98" in example
    assert all(paragraph in example for paragraph in notes["saswad_reference"].values())
    link = next(row.value for row in ui.markdown if "Download Kala Bala worksheet with notes (PDF)" in row.value)
    pdf = PdfReader(BytesIO(base64.b64decode(link.split("base64,")[1].split('"')[0])))
    selected, worked = [" ".join(p.extract_text().split()) for p in pdf.pages]
    assert worksheet["chart_id"] in selected and notes["chart_hora"] in selected
    assert "43 of 70" not in selected and "43 of 70" in worked
    assert "hour boundaries" in selected and "4.98" in worked
    assert all(f"{r['total_virupas']:.2f}" in selected for r in worksheet["kala_bala"]["rows"] if r["total_virupas"] is not None)


def test_sunless_event_search_omits_dependent_awards_without_erasing_the_other_strengths():
    from streamlit.testing.v1 import AppTest
    from astai.models import ChartResponse
    from test_private_library_ui import download

    birth = {**PUNE, "date_of_birth": "2025-06-21", "time_of_birth": "12:00:00", "timezone": "Europe/Helsinki",
             "latitude": 65.95, "longitude": 25.0}
    chart = TestClient(app).post("/v1/chart/calculate", json=birth).json()
    sheet = chart["kala_bala"]
    assert sheet["solar"]["sunrise"] is None and sheet["solar"]["third"] is None
    for row in sheet["rows"]:
        assert row["vara"] is None and row["hora"] is None and row["total_virupas"] is None
        assert row["tribhaga"] == (60 if row["planet"] == "Jupiter" else None)
        assert row["ayana"] is not None and row["paksha"] is not None
    assert any(a["code"] == "KALA_BALA_LIMIT" for a in chart["audit"])
    ui = AppTest.from_string("import streamlit as st\nfrom astai.kala_ui import kala_worksheet\n"
                             "kala_worksheet(st.session_state['chart'])")
    ui.session_state["chart"] = ChartResponse.model_validate(chart)
    ui.run()
    assert not ui.exception
    exported = download(ui, "Download Kala Bala worksheet (JSON)")
    assert "Hora is unavailable" in exported["reading_notes"]["chart_hora"]
    assert any(exported["reading_notes"]["chart_hora"] in item.value for item in ui.markdown)
    assert all(row["total_virupas"] is None for row in exported["kala_bala"]["rows"])


def test_mean_solar_midnight_and_noon_follow_longitude_and_new_moon_full_moon_are_distinct():
    from astai.engine.kala_bala import calculate_kala_bala
    from astai.models import ChartResponse

    chart = ChartResponse.model_validate(TestClient(app).post("/v1/chart/calculate", json=PUNE).json())
    # Controlled angular inputs at the public calculator seam.
    def rows_at(clock, moon):
        planets = [p.model_copy(update={"longitude_tropical": 0 if p.body == "Sun" else moon})
                   if p.body in ("Sun", "Moon") else p for p in chart.planets]
        local = datetime.fromisoformat("2025-01-06T" + clock + "+00:00")
        sheet = calculate_kala_bala(local, 90, planets, {r.planet: -24.0 for r in chart.kala_bala.rows},
                                    [], None, None, None)
        return {row.planet: row for row in sheet.rows}
    midnight, noon = rows_at("18:00:00", 0), rows_at("06:00:00", 180)
    assert (midnight["Sun"].natonnata, noon["Sun"].natonnata) == (0, 60)
    assert (midnight["Moon"].paksha, noon["Moon"].paksha) == (0, 120)
    assert (midnight["Sun"].paksha, noon["Sun"].paksha) == (60, 0)
    assert (noon["Sun"].ayana, noon["Saturn"].ayana, noon["Mercury"].ayana) == (0, 60, 60)


def test_unavailable_ingress_does_not_assign_a_month_or_year_lord(monkeypatch):
    import swisseph as swe

    def unavailable(*args):
        raise swe.Error("Sun crossing unavailable")
    monkeypatch.setattr(swe, "solcross_ut", unavailable)
    response = TestClient(app).post("/v1/chart/calculate", json=PUNE)
    assert response.status_code == 200
    sheet = response.json()["kala_bala"]
    assert sheet["month_ingress"] is None and sheet["year_ingress"] is None
    assert any("ingress" in w for w in sheet["warnings"])
    for row in sheet["rows"]:
        assert row["masa"] is None and row["abda"] is None and row["total_virupas"] is None
        assert row["ayana"] is not None and row["vara"] is not None
