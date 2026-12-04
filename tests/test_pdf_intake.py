from datetime import date, time
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader, PdfWriter
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas
from PIL import Image

from astai.api import app
from astai.pdf_intake import IntakeError, MAX_BYTES, MAX_PAGES, preview_pdf
from synthetic.pdf_inputs import BIRTH_ROWS, natal_pdf


def test_review_natal_fields_with_provenance_before_calculation():
    response = TestClient(app).post(
        "/v1/intake/pdf/preview", content=natal_pdf(annual=True),
        headers={"Content-Type": "application/pdf"},
    )
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    fields = response.json()["fields"]
    assert fields["date_of_birth"]["suggested"] == "2000-02-29"
    source = fields["date_of_birth"]["sources"][0]
    assert (source["page"], source["label"], source["snippet"]) == (2, "Date of Birth", "29 : 2 : 2000")
    assert fields["time_of_birth"]["suggested"] == "00:00:01"
    assert fields["name"]["suggested"] == "Pilot PDF"
    assert fields["place"]["suggested"] == "Pune"
    assert fields["latitude"]["suggested"] == "18.52"
    assert fields["longitude"]["suggested"] == "73.86"
    assert "chart" not in response.json()


def test_reordered_columns_and_compact_traditional_time_keep_their_own_sources():
    rows = tuple(reversed(BIRTH_ROWS))
    result = preview_pdf(natal_pdf(rows, columns=True, annual=True, traditional_time="0.00.1"))
    assert result.value("name") == "Pilot PDF"
    assert [s.page for s in result.fields["name"].sources] == [2, 3]
    assert result.value("time_of_birth") == "00:00:01"
    assert result.value("ayanamsa") == "Raman"
    conflicting = preview_pdf(natal_pdf(rows, columns=True, traditional_time="1.00.1"))
    field = conflicting.fields["time_of_birth"]
    assert field.suggested is None and "Conflicting" in field.reason
    assert {s.value for s in field.sources} == {"00:00:01", "01:00:01"}


def test_uncertain_fields_stay_blank_and_signed_coordinates_remain_distinct():
    rows = [
        ("Name", "Reader A"), ("Date of Birth", "03/04/2000"), ("Time of Birth", "7 PM"),
        ("Place of Birth", "Unknown town"), ("Latitude", "12° 30' 0\" S"), ("Longitude", "73.1 W"),
        ("Time Zone", "-04:30"),
    ]
    result = preview_pdf(natal_pdf(rows))
    assert result.value("date_of_birth") is None and result.value("time_of_birth") is None
    assert (result.value("latitude"), result.value("longitude"), result.value("timezone")) == ("-12.5", "-73.1", "UTC-04:30")
    assert result.fields["date_of_birth"].sources[0].snippet == "03/04/2000"
    assert result.value("place") == "Unknown town"
    corrected = preview_pdf(natal_pdf([("Date of Birth (DD/MM/YYYY)", "03/04/2000"), ("Time of Birth", "7:15 PM")]))
    assert corrected.value("date_of_birth") == "2000-04-03" and corrected.value("time_of_birth") == "19:15"
    assert corrected.value("place") is None


@pytest.mark.parametrize("birth_on_left", [True, False])
def test_natal_and_year_columns_keep_missing_birth_time_unresolved(birth_on_left):
    out = BytesIO()
    pdf = Canvas(out)
    pdf.drawString(35, 770, "AstroSage")
    pdf.drawString(35, 736, "Basic Details")
    birth_x, year_x = (45, 398) if birth_on_left else (398, 45)
    for x, y, text in (
        (birth_x, 700, "Janam (Birth)"), (year_x, 700, "Varsha (Year)"),
        (birth_x, 676, "23/09/1995"), (220, 676, "Date of Birth"), (year_x, 676, "23/09/2026"),
        (220, 650, "Time of Birth"), (year_x, 650, "19:15:44"),
    ):
        pdf.drawString(x, y, text)
    pdf.showPage()
    pdf.save()
    preview = preview_pdf(out.getvalue())
    assert preview.value("date_of_birth") == "1995-09-23"
    assert preview.value("time_of_birth") is None


def test_a_scan_malformed_encrypted_oversized_and_late_documents_offer_manual_recovery():
    api = TestClient(app)
    image = BytesIO()
    canvas = Canvas(image)
    canvas.drawImage(ImageReader(Image.new("RGB", (16, 16), "white")), 20, 20)
    canvas.showPage()
    canvas.save()
    encrypted = PdfWriter()
    encrypted.append(BytesIO(natal_pdf()))
    encrypted.encrypt("fictional")
    locked = BytesIO()
    encrypted.write(locked)
    many = PdfWriter()
    for _ in range(MAX_PAGES + 1):
        many.add_blank_page(width=300, height=400)
    over_pages = BytesIO()
    many.write(over_pages)
    for content, status, message in (
        (image.getvalue(), 422, "Basic Details"), (b"ordinary text", 422, "PDF header"),
        (b"%PDF-1.4\nunfinished", 422, "could not be decoded"), (locked.getvalue(), 422, "password-protected"),
        (over_pages.getvalue(), 422, "64 pages"), (b" " * (MAX_BYTES + 1), 413, "5 MiB"),
    ):
        r = api.post("/v1/intake/pdf/preview", content=content, headers={"content-type": "application/pdf"})
        assert r.status_code == status and message in r.json()["detail"]
        assert r.headers["cache-control"] == "no-store"
    with pytest.raises(IntakeError, match="timed out"):
        preview_pdf(natal_pdf(), timeout=0.001)
    assert preview_pdf(natal_pdf()).value("name") == "Pilot PDF"


def test_rotated_single_chart_and_multiple_people_in_one_document():
    writer = PdfWriter()
    page = PdfReader(BytesIO(natal_pdf())).pages[0]
    writer.add_page(page.rotate(90))
    out = BytesIO()
    writer.write(out)
    assert preview_pdf(out.getvalue()).value("place") == "Pune"
    writer.append(BytesIO(natal_pdf([("Name", "Second reader"), ("Time of Birth", "12:25:07")])))
    combined = BytesIO()
    writer.write(combined)
    with pytest.raises(IntakeError, match="one natal chart"):
        preview_pdf(combined.getvalue())


def test_corrected_import_and_manual_entry_generate_the_same_chart_and_reports(tmp_path, monkeypatch):
    from test_private_library_ui import click, start_app

    monkeypatch.setenv("ASTAI_STORE_DIR", str(tmp_path / "private"))
    monkeypatch.delenv("ASTAI_EPHE_PATH", raising=False)
    imported = start_app()
    imported.file_uploader[0].upload("fictional.pdf", natal_pdf(), "application/pdf").run()
    assert not imported.exception and "astai_chart" not in imported.session_state
    assert imported.sidebar.text_input[0].value == "Pilot PDF"
    assert imported.date_input[0].value == date(2000, 2, 29)
    assert imported.time_input[0].value == time(0, 0, 1)
    imported.time_input[0].set_value(time(0, 1, 1)).run()
    click(imported, "Confirm and calculate Kundali")
    assert "pdf_preview" not in imported.session_state
    assert imported.file_uploader[0].value is None

    manual = start_app()
    manual.selectbox(key="birth_place_Maharashtra").select("Pune").run()
    manual.checkbox(key="exact_coordinates_Maharashtra_Pune").check().run()
    manual.number_input(key="latitude_Maharashtra_Pune_True").set_value(18.52)
    manual.number_input(key="longitude_Maharashtra_Pune_True").set_value(73.86)
    manual.sidebar.text_input[0].input("Pilot PDF")
    manual.date_input[0].set_value(date(2000, 2, 29))
    manual.time_input[0].set_value(time(0, 1, 1)).run()
    click(manual, "Calculate Kundali")
    assert imported.session_state["astai_chart"] == manual.session_state["astai_chart"]
    for ui in (manual, imported):
        ui.text_input(key="astai_analysis_time").input("2026-12-01T00:00:00+00:00").run()
        click(ui, "Generate career guide")
        click(ui, "Generate life overview")
    for key in ("session_guides", "session_life"):
        expected, actual = manual.session_state[key][0], imported.session_state[key][0]
        assert actual.model_dump(exclude={"revision_id", "created_at", "elapsed_ms"}) == expected.model_dump(
            exclude={"revision_id", "created_at", "elapsed_ms"}
        )
    assert not (tmp_path / "private").exists()


def test_partial_import_requires_field_corrections_and_unlisted_place_reopens(tmp_path, monkeypatch):
    from test_private_library_ui import click, start_app

    monkeypatch.setenv("ASTAI_STORE_DIR", str(tmp_path))
    monkeypatch.delenv("ASTAI_EPHE_PATH", raising=False)
    ui = start_app()
    rows = (("Name", "Pilot town"), ("Date of Birth", "01/02/2000"), ("Time of Birth", "11:42"),
            ("Place of Birth", "Example Hamlet"), ("Latitude", "18 : 30 : N"), ("Time Zone", "-04:00"))
    ui.file_uploader[0].upload("partial.pdf", natal_pdf(rows), "application/pdf").run()
    assert not ui.exception and ui.date_input[0].value is None
    assert next(s for s in ui.selectbox if s.label == "State / Union Territory").value is None
    ui.date_input[0].set_value(date(2000, 2, 1))
    next(s for s in ui.selectbox if s.label == "State / Union Territory").select("Maharashtra").run()
    next(s for s in ui.selectbox if s.label == "City / town").select("Enter an unlisted Indian city or town").run()
    assert next(s for s in ui.text_input if s.label == "Unlisted Indian city or town").value == "Example Hamlet"
    assert not any(b.label == "Confirm and calculate Kundali" for b in ui.button)
    assert next(n for n in ui.number_input if n.label == "Longitude").value is None
    next(n for n in ui.number_input if n.label == "Longitude").set_value(73.75).run()
    assert any("historical offset" in w.value for w in ui.warning)
    click(ui, "Confirm and calculate Kundali")
    birth = ui.session_state["astai_chart"].input
    assert (birth.place_name, birth.latitude, birth.longitude, birth.timezone) == (
        "Example Hamlet, Maharashtra, India", 18.5, 73.75, "Asia/Kolkata",
    )
    click(ui, "Save on this device")
    click(ui, "Open saved chart")
    assert next(s for s in ui.text_input if s.label == "Unlisted Indian city or town").value == "Example Hamlet"
    assert ui.session_state["astai_chart"].input.model_dump() == birth.model_dump()
    assert not ui.warning


def test_discard_rejection_session_isolation_and_idle_cleanup(tmp_path, monkeypatch):
    import time as clock
    from test_private_library_ui import calculate, click, start_app

    monkeypatch.setenv("ASTAI_STORE_DIR", str(tmp_path / "private"))
    monkeypatch.delenv("ASTAI_EPHE_PATH", raising=False)
    first, second = start_app(), start_app()
    calculate(first, "Existing chart")
    original = first.session_state["astai_chart"]
    first.file_uploader[0].upload("bad.pdf", b"%PDF-missing", "application/pdf").run()
    assert first.file_uploader[0].value is None and first.session_state["astai_chart"] == original
    click(first, "Continue with manual entry")
    first.file_uploader[0].upload("a.pdf", natal_pdf(), "application/pdf").run()
    assert "pdf_preview" not in second.session_state and second.sidebar.text_input[0].value == ""
    second.file_uploader[0].upload("b.pdf", natal_pdf([("Name", "Different reader")]), "application/pdf").run()
    assert second.sidebar.text_input[0].value == "Different reader"
    click(first, "Discard import and use manual entry")
    assert first.sidebar.text_input[0].value == "Existing chart"
    assert "pdf_preview" not in first.session_state and first.session_state["astai_chart"] == original
    second.session_state["private_last_activity"] = clock.monotonic() - 1801
    second.run()
    assert "pdf_preview" not in second.session_state and second.file_uploader[0].value is None
    assert second.sidebar.text_input[0].value == "" and not (tmp_path / "private").exists()
