from datetime import datetime
import json
from pathlib import Path

from fastapi.testclient import TestClient

from astai.api import app


EXAMPLE = json.loads((Path(__file__).parent / "fixtures" / "kp_career_pune.json").read_text())
ENDPOINT = "/v1/chart/kp/career-convergence"


def test_career_comparison_matches_independent_pune_worksheet():
    response = TestClient(app).post(ENDPOINT, json={k: EXAMPLE[k] for k in ("birth", "consultation")})
    assert response.status_code == 200, response.text
    sheet = response.json()
    natal = sheet["natal"]["positions"]
    assert natal["chart_id"] != sheet["consultation"]["positions"]["chart_id"]
    assert natal["profile"] == sheet["consultation"]["positions"]["profile"] == "Swiss Krishnamurti (SIDM_KRISHNAMURTI)"
    assert sheet["period_year_days"] == 365.25
    assert [[row["cusp"], row["sub_lord"], row["houses"]] for row in sheet["cusps"]] == EXAMPLE["cusps"]
    for row, expected in zip(sheet["periods"], EXAMPLE["periods"], strict=True):
        period = row["period"]
        assert (period["level"], period["lord"]) == (expected["level"], expected["lord"])
        assert (row["houses"], row["favourable"], row["negating"]) == (expected["houses"], expected["fav"], expected["neg"])
        assert [m["role"] for m in row["matches"] if m["kind"] == "Direct"] == expected["direct"]
        assert [m["role"] for m in row["matches"] if m["kind"] == "Node representative"] == expected["node"]
        for field, target in zip(("start", "end"), expected[natal["backend"]], strict=True):
            assert abs((datetime.fromisoformat(period[field]) - datetime.fromisoformat(target)).total_seconds()) < 2
        assert row["period_sources"][0].startswith("/vimshottari/")
    assert [row["balance"] for row in sheet["periods"]] == ["Mixed", "Favourable only", "Mixed"]
    assert sheet["timing_status"] == "Withheld"


def test_supplement_scores_the_star_and_sub_lords_of_current_and_following_ad():
    sheet = TestClient(app).post(ENDPOINT, json={k: EXAMPLE[k] for k in ("birth", "consultation")}).json()
    rows = sheet["ad_nets"]
    assert [[r["which"], r["period"]["lord"], r["star_lord"], r["sub_lord"], r["houses"], r["net"]]
            for r in rows] == EXAMPLE["ad_nets"]
    assert rows[0]["period"]["end"] == rows[1]["period"]["start"]
    assert rows[1]["period"]["parent_path"] == ["Sun"]
    assert rows[1]["conflicting_cusps"] == [2]
    assert sheet["timing_status"] == "Withheld"


def test_coverage_boundaries_use_the_saved_birth_periods_and_keep_unavailable_results_empty(pune_archive):
    from astai.engine import calculate_chart
    from astai.kp_career import career_convergence
    from astai.kp_consultation import Consultation, ruling_planets
    from astai.models import ChartResponse

    birth = ChartResponse.model_validate(pune_archive["snapshot"]["chart"])
    frozen = birth.model_dump_json()
    def compare(instant):
        consultation = Consultation(**{**EXAMPLE["consultation"], "local_datetime": instant})
        return career_convergence(birth, ruling_planets(calculate_chart(consultation.chart_input())))

    for instant in ("1999-01-01T12:00:00", birth.vimshottari.coverage_end.replace(tzinfo=None)):
        sheet = compare(instant)
        assert len(sheet.cusps) == 4 and not sheet.periods and not sheet.ad_nets
        assert any("covers this instant" in note for note in sheet.omissions)
    original = compare(EXAMPLE["consultation"]["local_datetime"])
    from datetime import timedelta
    boundary = original.periods[-1].period.end.replace(tzinfo=None)
    earlier = compare(boundary - timedelta(microseconds=1))
    after = compare(boundary)
    assert earlier.periods[-1].period.lord == "Rahu"
    assert after.periods[-1].period.lord == "Jupiter"
    assert earlier.periods[-1].period.end == after.periods[-1].period.start
    assert all(sheet.natal == original.natal for sheet in (earlier, after))
    assert birth.model_dump_json() == frozen


def test_career_explorer_uses_selected_chart_and_console_downloads_match(tmp_path, monkeypatch):
    import base64
    from io import BytesIO
    from pypdf import PdfReader
    from test_private_library_ui import calculate, click, download, start_app

    monkeypatch.setenv("ASTAI_STORE_DIR", str(tmp_path / "device"))
    ui = start_app()
    calculate(ui, "Fictional career comparison")
    assert "Career convergence" in [tab.label for tab in ui.tabs]
    label = "Download career convergence (JSON)"
    assert not any(label in row.value for row in ui.markdown)
    clock = next(field for field in ui.text_input if field.label == "Consultation local date and time")
    clock.input(EXAMPLE["consultation"]["local_datetime"]).run()
    click(ui, "Calculate ruling planets")
    sheet = download(ui, label)
    birth = ui.session_state["astai_chart"].input.model_dump(mode="json")
    here = {**EXAMPLE["consultation"], "place_name": birth["place_name"], "ephemeris_policy": birth["ephemeris_policy"]}
    assert sheet["natal_coordinate_source"] == ui.session_state["astai_coordinate_source"] == "city_reference"
    payload = {"birth": birth, "consultation": here, "natal_coordinate_source": sheet["natal_coordinate_source"]}
    assert sheet == TestClient(app).post(ENDPOINT, json=payload).json()
    for column, count in (("Natal cusp", 4), ("Level", 3), ("Antardasha", 2)):
        assert any(column in df.value.columns and len(df.value) == count for df in ui.dataframe)
    html = next(row.value for row in ui.markdown if "Download career convergence (PDF)" in row.value)
    page_text = [page.extract_text() for page in PdfReader(BytesIO(base64.b64decode(html.split("base64,")[1].split('"')[0]))).pages]
    assert len(page_text) == 2
    assert all(word in page_text[0] for word in ("Career convergence", "Period lords", "Rahu", "Mixed"))
    assert all(word in page_text[1] for word in ("Following AD", "T3", "Withheld"))
    from datetime import time
    ui.time_input[0].set_value(time(1, 2, 3)).run()
    assert not any(label in row.value for row in ui.markdown)
    click(ui, "Recalculate Kundali")
    assert not any(label in row.value for row in ui.markdown)


def test_missing_audits_and_incomplete_periods_preserve_the_other_evidence(pune_archive):
    from astai.engine import calculate_chart
    from astai.kp_career import career_convergence
    from astai.kp_consultation import Consultation, ruling_planets
    from astai.models import ChartResponse

    chart = ChartResponse.model_validate(pune_archive["snapshot"]["chart"])
    consultation = ruling_planets(calculate_chart(Consultation(**EXAMPLE["consultation"]).chart_input()))
    for missing, count in [("VIMSHOTTARI", 4), ("SIDEREAL_STANDARD", 0)]:
        changed = chart.model_copy(update={"audit": [a for a in chart.audit if a.code != missing]})
        sheet = career_convergence(changed, consultation)
        assert len(sheet.cusps) == count
        assert sheet.omissions and not (sheet.periods or sheet.ad_nets)
        assert sheet.consultation == consultation and sheet.timing_status == "Withheld"
    path = chart.vimshottari.pratyantardashas
    when = datetime.fromisoformat(consultation.positions.utc_datetime)
    broken = [p.model_copy(update={"lord": "Unspecified"}) if p.start <= when < p.end else p for p in path]
    timeline = chart.vimshottari.model_copy(update={"pratyantardashas": broken})
    sheet = career_convergence(chart.model_copy(update={"vimshottari": timeline}), consultation)
    assert len(sheet.cusps) == 4 and not sheet.periods and not sheet.ad_nets
    assert any("nine grahas" in note for note in sheet.omissions)


def test_relocating_the_consultation_changes_role_matches_at_the_same_natal_period():
    client = TestClient(app)
    request = {k: EXAMPLE[k] for k in ("birth", "consultation")}
    pune = client.post(ENDPOINT, json=request).json()
    here = {**request["consultation"], "place_name": "Kolkata", "latitude": 22.5726, "longitude": 88.3639}
    kolkata = client.post(ENDPOINT, json={**request, "consultation": here}).json()
    assert pune["natal_snapshot_id"] == kolkata["natal_snapshot_id"]
    assert pune["natal"] == kolkata["natal"] and pune["cusps"] == kolkata["cusps"]
    assert [p["period"] for p in pune["periods"]] == [p["period"] for p in kolkata["periods"]]
    assert pune["periods"][0]["match_weight"] == "Low"
    assert kolkata["periods"][0]["matches"] == [] and kolkata["periods"][0]["match_weight"] is None
    assert kolkata["periods"][0]["balance"] == "Mixed"
    assert kolkata["timing_status"] == pune["timing_status"] == "Withheld"
