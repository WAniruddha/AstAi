from datetime import date, time
from pathlib import Path

from streamlit.testing.v1 import AppTest


def click(ui, label):
    next(button for button in ui.button if button.label == label).click().run()
    assert not ui.exception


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
    assert first.session_state["private_open_run"] != next(
        s for s in second.selectbox if s.label == "Saved revision").value
    reopened = start_app()
    next(box for box in reopened.checkbox if box.label == "Reopen a saved library").check().run()
    next(field for field in reopened.text_input if field.label == "Recovery key").input(key).run()
    click(reopened, "Unlock saved charts")
    click(reopened, "Open saved chart")
    assert reopened.session_state["astai_chart"].input.name == "Fictional A"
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


def test_owned_exports_round_trip_and_logs_exclude_personal_values(tmp_path, monkeypatch, caplog):
    import base64
    import json
    import re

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
    def download(label):
        html = next(row.value for row in ui.markdown if label in row.value)
        encoded = re.search(r'data:application/json;base64,([^"]+)', html).group(1)
        return json.loads(base64.b64decode(encoded))
    assert download("Download saved chart JSON")["chart"]["input"]["name"] == alias
    assert download(f"Download report {report[:12]}")["report_id"] == report
    assert alias not in caplog.text
    assert owner not in caplog.text
