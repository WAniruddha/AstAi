from datetime import date, time
from itertools import islice
from pathlib import Path

from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from astai import career_rules
from astai.api import app
from astai.career_ledger import EvidencePacket
from synthetic.chart_inputs import chart_requests


def test_stateless_api_uses_snapshot_revision_and_never_releases_drafts(tmp_path, monkeypatch):
    monkeypatch.setattr(career_rules, "APPROVALS", {})
    device = tmp_path / "private"
    monkeypatch.setenv("ASTAI_STORE_DIR", str(device))
    client = TestClient(app)
    request = next(islice(chart_requests(), 88, None))
    request["birth"]["name"] = "PII-Sentinel"
    snapshot = client.post("/v1/chart/snapshot", json=request).json()
    response = client.post("/v1/career/evidence?include_experimental=true", json=request)
    assert response.status_code == 200
    packet = EvidencePacket.model_validate(response.json())
    assert (packet.snapshot_id, packet.mode, packet.findings) == (snapshot["snapshot_id"], "released", [])
    assert packet.as_of.isoformat() == "2026-12-01T00:00:00+00:00"
    assert packet.facts["D1.SAV.Cancer"].value == 34
    assert "PII-Sentinel" not in response.text
    assert "Mysuru" not in response.text
    assert not {"chart", "birth", "input"} & response.json().keys()
    assert client.post("/v1/career/evidence?include_experimental=true", json=request).content == response.content
    request["as_of"] = "2026-12-02T00:00:00Z"
    later = client.post("/v1/career/evidence", json=request).json()
    assert later["snapshot_id"] != packet.snapshot_id and later["rule_pack_hash"] == packet.rule_pack_hash
    assert client.post("/v1/career/evidence", json={}).status_code == 422
    assert not device.exists()


def test_streamlit_preview_uses_the_open_chart_and_only_saves_on_request(tmp_path, monkeypatch):
    monkeypatch.setattr(career_rules, "APPROVALS", {})
    directory = tmp_path / "device"
    monkeypatch.setenv("ASTAI_STORE_DIR", str(directory))
    monkeypatch.delenv("ASTAI_EPHE_PATH", raising=False)
    ui = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "streamlit_app.py"),
                           default_timeout=30).run()

    def click(label):
        next(b for b in ui.button if b.label == label).click().run()
        assert not ui.exception

    def checkbox(label):
        return next(c for c in ui.checkbox if c.label == label)

    def value_visible(text):
        return any(text in m.value for m in ui.markdown)

    ui.selectbox(key="birth_state").select("Karnataka").run()
    ui.selectbox(key="birth_place_Karnataka").select("Mysuru").run()
    ui.date_input[0].set_value(date(1994, 9, 30))
    ui.time_input[0].set_value(time(9, 20, 28))
    ui.sidebar.text_input[0].input("Review A").run()
    click("Calculate Kundali")
    assert any("No career rules have domain-review approval" in info.value for info in ui.info)
    checkbox("Inspect draft rules").check().run()
    assert value_visible("Verdict: + · Confidence: Medium")
    checkbox("Include experimental rules (T3)").check().run()
    assert value_visible("Verdict: + · Confidence: Medium")
    assert not directory.exists()
    click("Save on this device")
    saved = ui.session_state["private_open_run"]
    ui.date_input[0].set_value(date(1963, 10, 18))
    ui.time_input[0].set_value(time(19, 24, 25)).run()
    assert value_visible("Verdict: + · Confidence: Medium")
    click("Recalculate Kundali")
    assert value_visible("Verdict: mixed · Confidence: Low")
    click("Save on this device")
    next(s for s in ui.selectbox if s.label == "Saved revision").select(saved).run()
    click("Open saved chart")
    assert not checkbox("Inspect draft rules").value
    assert not checkbox("Include experimental rules (T3)").value
    checkbox("Inspect draft rules").check().run()
    assert value_visible("Verdict: + · Confidence: Medium")
