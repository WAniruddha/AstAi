import base64
from datetime import date, time
import json
import os
from pathlib import Path
import re

import pytest
from streamlit.testing.v1 import AppTest


def click(ui, label):
    next(button for button in ui.button if button.label == label).click().run()
    assert not ui.exception


def download(ui, label):
    html = next(row.value for row in ui.markdown if label in row.value)
    encoded = re.search(r'data:application/json;base64,([^"]+)', html).group(1)
    return json.loads(base64.b64decode(encoded))


def revision_picker(ui):
    return next(box for box in ui.selectbox if box.label == "Saved revision")


def start_app():
    return AppTest.from_file(str(Path(__file__).resolve().parents[1] / "streamlit_app.py"),
                             default_timeout=30).run()


def calculate(ui, alias):
    ui.selectbox(key="birth_place_Maharashtra").select("Pune").run()
    ui.date_input[0].set_value(date(2000, 2, 29))
    ui.time_input[0].set_value(time(0, 0, 1))
    ui.sidebar.text_input[0].input(alias).run()
    click(ui, "Calculate Kundali")


def test_private_save_reopen_delete_two_sessions(tmp_path, monkeypatch):
    directory = tmp_path / "device"
    monkeypatch.setenv("ASTAI_STORE_DIR", str(directory))
    monkeypatch.delenv("ASTAI_EPHE_PATH", raising=False)
    first, second = start_app(), start_app()
    calculate(first, "Fictional A")
    calculate(second, "Fictional B")
    assert not directory.exists()
    assert first.session_state["astai_chart"].input.name == "Fictional A"
    click(first, "Save on this device")
    next(box for box in first.checkbox if box.label == "Show recovery key").check().run()
    key = first.session_state["private_owner"]
    assert key in [item.value for item in first.code]
    click(second, "Save on this device")
    assert second.session_state["private_owner"] != key
    assert first.session_state["private_open_run"] != revision_picker(second).value
    assert all("Fictional A" not in label for label in revision_picker(second).options)
    reopened = start_app()
    next(box for box in reopened.checkbox if box.label == "Reopen a saved library").check().run()
    next(field for field in reopened.text_input if field.label == "Recovery key").input(key).run()
    click(reopened, "Unlock saved charts")
    click(reopened, "Open saved chart")
    assert reopened.session_state["astai_chart"].input.name == "Fictional A"
    assert not reopened.warning
    assert reopened.sidebar.text_input[0].value == "Fictional A"
    next(box for box in reopened.checkbox if box.label == "Export saved revision").check().run()
    assert any("Download saved chart JSON" in row.value for row in reopened.markdown)
    click(reopened, "Delete saved chart and reports")
    assert "astai_chart" not in reopened.session_state
    first.run()
    assert "astai_chart" not in first.session_state
    assert second.session_state["astai_chart"].input.name == "Fictional B"


def test_idle_session_forgets_draft_chart_and_unlock_key(tmp_path, monkeypatch):
    import time as clock
    monkeypatch.setenv("ASTAI_STORE_DIR", str(tmp_path / "pilot"))
    monkeypatch.delenv("ASTAI_EPHE_PATH", raising=False)
    ui = start_app()
    calculate(ui, "Fictional idle")
    click(ui, "Save on this device")
    ui.session_state["private_last_activity"] = clock.monotonic() - 1801
    ui.run()
    assert not ui.exception
    assert "astai_chart" not in ui.session_state
    assert "private_owner" not in ui.session_state
    assert ui.sidebar.text_input[0].value == ""


@pytest.mark.parametrize("use_files", [False, True], ids=["strict-without-files", "strict-with-files"])
def test_reopen_keeps_archived_backend_and_readers_until_explicit_calculation(tmp_path, monkeypatch, use_files):
    from astai.private_store import PrivateStore

    swiss = os.environ.get("ASTAI_EPHE_PATH") if use_files else None
    if use_files and not swiss:
        pytest.skip("Configure file-backed Swiss Ephemeris to exercise a successful backend change")
    empty = tmp_path / "empty-ephemeris"
    empty.mkdir()
    directory = tmp_path / "device"
    monkeypatch.setenv("ASTAI_STORE_DIR", str(directory))
    monkeypatch.delenv("ASTAI_EPHE_PATH", raising=False)
    monkeypatch.setenv("SE_EPHE_PATH", str(empty))
    ui = start_app()
    calculate(ui, "Fictional archived reader")
    click(ui, "Generate career guide")
    click(ui, "Generate life overview")
    career_id = ui.session_state["session_guides"][0].revision_id
    life_id = ui.session_state["session_life"][0].revision_id
    click(ui, "Save on this device")
    owner, run = ui.session_state["private_owner"], ui.session_state["private_open_run"]
    store = PrivateStore(directory)
    archived = store.load(owner, run)
    assert archived.chart.metadata.actual_ephemeris_backend == "moshier"

    monkeypatch.setenv("ASTAI_EPHE_PATH", swiss or str(empty))
    monkeypatch.setenv("SE_EPHE_PATH", swiss or str(empty))
    click(ui, "Open saved chart")
    assert ui.session_state["private_open_run"] == run
    assert next(w for w in ui.selectbox if w.label == "Saved career guide revision").value == career_id
    assert next(w for w in ui.selectbox if w.label == "Life overview revision").value == life_id
    assert any(career_id in c.value for c in ui.caption) and any(life_id in c.value for c in ui.caption)
    assert not ui.error
    worksheet = download(ui, "Download KP tables (JSON)")
    assert worksheet["backend"] == "moshier" and worksheet["chart_id"] == archived.chart_id
    assert any("Download KP tables (PDF)" in row.value for row in ui.markdown)
    ui.time_input[0].set_value(time(0, 1, 1)).run()
    assert any("last calculated result" in warning.value for warning in ui.warning)
    assert not {"Saved career guide revision", "Life overview revision"} & {w.label for w in ui.selectbox}
    assert not any("Download KP tables" in row.value for row in ui.markdown)
    assert ui.session_state["private_open_run"] == run
    ui.time_input[0].set_value(time(0, 0, 1)).run()
    assert download(ui, "Download KP tables (JSON)") == worksheet

    click(ui, "Recalculate Kundali")
    if swiss:
        assert "private_open_run" not in ui.session_state
        computed = ui.session_state["astai_chart"].metadata
        assert computed.ephemeris_policy == "strict_swiss"
        assert computed.actual_ephemeris_backend in ("swiss", "jpl")
        assert download(ui, "Download KP tables (JSON)")["backend"] == computed.actual_ephemeris_backend
    else:
        assert any("Calculation failed" in error.value for error in ui.error)
        assert ui.session_state["private_open_run"] == run
    assert store.load(owner, run) == archived
    assert set(store.list_reports(owner, run)) == {career_id, life_id}


def test_owned_exports_round_trip_and_logs_exclude_personal_values(tmp_path, monkeypatch, caplog):
    from astai.private_store import JobSpec, PrivateStore, ReportBody

    monkeypatch.setenv("ASTAI_STORE_DIR", str(tmp_path))
    monkeypatch.delenv("ASTAI_EPHE_PATH", raising=False)
    ui = start_app()
    alias = "Fictional export sentinel"
    calculate(ui, alias)
    click(ui, "Save on this device")
    owner, run = ui.session_state["private_owner"], ui.session_state["private_open_run"]
    store = PrivateStore(tmp_path)
    job = store.create_job(owner, run, JobSpec(kind="fixture", rule_version="r",
                                               model_version="local", template_version="t"))
    report = store.complete(owner, store.claim(owner, job), ReportBody(sections={"fixture": "text"}))
    next(box for box in ui.checkbox if box.label == "Export saved revision").check().run()
    assert download(ui, "Download saved chart JSON")["chart"]["input"]["name"] == alias
    assert download(ui, f"Download report {report[:12]}")["report_id"] == report
    assert alias not in caplog.text
    assert owner not in caplog.text


def test_open_export_and_delete_older_revision_by_birth_time(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTAI_STORE_DIR", str(tmp_path))
    ui = start_app()
    calculate(ui, "Pilot A")
    ui.selectbox(key="birth_state").select("Karnataka").run()
    ui.selectbox(key="birth_place_Karnataka").select("Bengaluru").run()
    ui.checkbox(key="exact_coordinates_Karnataka_Bengaluru").check().run()
    ui.number_input(key="latitude_Karnataka_Bengaluru_True").set_value(12.98)
    ui.number_input(key="longitude_Karnataka_Bengaluru_True").set_value(77.59)
    ui.number_input(key="elevation_Karnataka_Bengaluru_True").set_value(920.0)
    ui.number_input(key="time_uncertainty").set_value(5.0)
    ui.selectbox(key="node_model").select("true")
    ui.selectbox(key="d7_method").select("AstroSage D7 published-table compatibility").run()
    click(ui, "Recalculate Kundali")
    click(ui, "Save on this device")
    older = revision_picker(ui).value
    ui.time_input[0].set_value(time(0, 1, 1)).run()
    click(ui, "Recalculate Kundali")
    click(ui, "Save on this device")
    newer = revision_picker(ui).value
    assert older != newer

    picker = revision_picker(ui)
    assert len(picker.options) == 2
    for run, birth_time in [(older, "00:00:01"), (newer, "00:01:01")]:
        label = picker.format_func(run)
        assert "Pilot A" in label and f"2000-02-29 {birth_time}" in label and "saved " in label

    picker.select(older).run()
    click(ui, "Open saved chart")
    assert revision_picker(ui).value == older
    assert ui.date_input[0].value == date(2000, 2, 29)
    assert ui.time_input[0].value == time(0, 0, 1)
    assert not ui.warning
    ui.time_input[0].set_value(time(0, 2, 1)).run()
    assert any("last calculated result" in item.value for item in ui.warning)
    next(box for box in ui.checkbox if box.label == "Export saved revision").check().run()
    birth = download(ui, "Download saved chart JSON")["chart"]["input"]
    assert (birth["time_of_birth"], birth["place_name"]) == ("00:00:01", "Bengaluru, Karnataka, India")
    assert (birth["latitude"], birth["longitude"], birth["elevation_m"]) == (12.98, 77.59, 920.0)

    click(ui, "Delete saved chart and reports")
    assert len(revision_picker(ui).options) == 1
    assert revision_picker(ui).value == newer
    click(ui, "Open saved chart")
    assert ui.time_input[0].value == time(0, 1, 1)
    assert not ui.warning


def test_deleting_a_stale_selection_leaves_the_other_revision_intact(tmp_path, monkeypatch):
    from astai.private_store import PrivateStore

    monkeypatch.setenv("ASTAI_STORE_DIR", str(tmp_path))
    ui = start_app()
    calculate(ui, "Pilot A")
    click(ui, "Save on this device")
    older = revision_picker(ui).value
    ui.time_input[0].set_value(time(0, 1, 1)).run()
    click(ui, "Recalculate Kundali")
    click(ui, "Save on this device")
    newer = revision_picker(ui).value
    revision_picker(ui).select(older).run()
    store = PrivateStore(tmp_path)
    owner = ui.session_state["private_owner"]
    store.delete(owner, older)  # Another session removes the selection before this click.
    click(ui, "Delete saved chart and reports")
    assert [row.id for row in store.list_runs(owner)] == [newer]
