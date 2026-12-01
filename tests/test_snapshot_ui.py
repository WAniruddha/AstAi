from datetime import date, time, timedelta
from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_confirm_override_stale_result_and_running_period(monkeypatch):
    monkeypatch.delenv("ASTAI_EPHE_PATH", raising=False)
    app_path = Path(__file__).resolve().parents[1] / "streamlit_app.py"
    ui = AppTest.from_file(str(app_path), default_timeout=30).run()
    ui.selectbox(key="birth_place_Maharashtra").select("Pune").run()
    assert ui.number_input(key="latitude_Maharashtra_Pune_False").disabled
    assert ui.number_input(key="longitude_Maharashtra_Pune_False").disabled
    ui.date_input[0].set_value(date(2000, 2, 29))
    ui.time_input[0].set_value(time(0, 0, 1)).run()
    assert not any(b.label in ("Calculate Kundali", "Recalculate Kundali") for b in ui.button)
    assert any("Enter a name" in item.value for item in ui.info)
    ui.sidebar.text_input[0].input("Pilot A").run()
    ui.button[0].click().run()
    assert not ui.exception
    chart = ui.session_state["astai_chart"]
    assert chart.input.latitude == 18.5204
    assert chart.input.longitude == 73.8567
    assert chart.input.time_of_birth == time(0, 0, 1)
    assert ui.session_state["astai_coordinate_source"] == "city_reference"
    assert any(tab.label == "Career evidence" for tab in ui.tabs)

    boundary = chart.vimshottari.mahadashas[0].end
    for instant, lord in [(boundary - timedelta(microseconds=1), "Ketu"), (boundary, "Venus")]:
        ui.text_input(key="astai_analysis_time").input(instant.isoformat()).run()
        assert any(row.value.startswith(f"MD: {lord} ·") for row in ui.markdown)
        assert not ui.exception

    ui.checkbox(key="exact_coordinates_Maharashtra_Pune").check().run()
    ui.number_input(key="latitude_Maharashtra_Pune_True").set_value(18.500001).run()
    assert any("last calculated result" in item.value for item in ui.warning)
    assert ui.session_state["astai_chart"].input.latitude == chart.input.latitude
    ui.button[0].click().run()
    assert not ui.exception
    assert ui.session_state["astai_chart"].input.latitude == 18.500001
    assert ui.session_state["astai_coordinate_source"] == "manual_override"
    ui.checkbox(key="exact_coordinates_Maharashtra_Pune").uncheck().run()
    assert ui.number_input(key="latitude_Maharashtra_Pune_False").value == 18.5204
    ui.sidebar.text_input[0].input(" ").run()
    assert not any(b.label in ("Calculate Kundali", "Recalculate Kundali") for b in ui.button)
    assert any("incomplete" in item.value for item in ui.warning)
