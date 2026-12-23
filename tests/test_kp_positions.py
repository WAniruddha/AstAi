import base64
from datetime import date, datetime, time, timezone
from hashlib import sha256
from io import BytesIO
import json
from math import nextafter
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader
import swisseph as swe

from evaluation.kp_reference import PRIVATE_OUTPUT_SUPPORTED
from astai.api import app
from astai.engine import calculate_chart
from astai.evidence import chart_identifier, project_snapshot
from astai.kp import KPTables, absolute_dms, kp_new_ayanamsa, kp_row, kp_tables
from astai.kp_pdf import kp_pdf
from astai.models import BirthData, ChartResponse

REFERENCE = json.loads((Path(__file__).parent / "fixtures/astrosage_kp_saswad_2000.json").read_text())
LORDS = {"MON": "Moon", "MAR": "Mars", "SUN": "Sun", "MER": "Mercury", "JUP": "Jupiter",
         "VEN": "Venus", "SAT": "Saturn", "RAH": "Rahu", "KET": "Ketu"}


def angle(dms):
    deg, minute, sec = map(int, dms.split("-"))
    return (3600 * deg + 60 * minute + sec) / 3600


def test_every_lord_at_the_24_printed_longitudes():
    for group in ("cusps", "planets"):
        for label, (degree, *lords) in REFERENCE[group].items():
            row = kp_row(label, angle(degree), "printed")
            assert [row.rash, row.nak, row.sub, row.ss] == [LORDS[lord] for lord in lords]


@pytest.mark.parametrize(("place", "differences", "spread"), [
    ("Delhi", ((6, "SS", "KET", "MER"),), 5.29),
    ("Agra", (), 7.81),
])
def test_public_cusp_controls(place, differences, spread):
    from evaluation.kp_reference import CUSP_CONTROLS, check_cusps

    reference = next(ref for ref in json.loads(CUSP_CONTROLS.read_text()) if ref["birth"]["place_name"] == place)
    chart = calculate_chart(BirthData(**reference["birth"], ephemeris_policy="allow_moshier"))
    tables = kp_tables(chart)
    assert tables.utc_datetime[11:19] == {"Delhi": "18:23:18", "Agra": "13:00:00"}[place]
    assert tables.ayanamsa_degrees == pytest.approx(angle(reference["printed_ayanamsa_dms"]), abs=0.5 / 3600, rel=0)
    check = check_cusps(reference, tables, chart.metadata.julian_day_ut)
    assert check.at_printed_degrees == ()
    assert check.at_birth == check.at_printed_time == differences
    assert check.printed_clock_spread == pytest.approx(spread, abs=0.01)
    assert check.birth_clock_error < 0.001


def test_saswad_cusp_sensitivity_at_the_recorded_second(private_reference):
    from evaluation.kp_reference import check_cusps

    birth = BirthData(**REFERENCE["birth"], ephemeris_policy="allow_moshier")
    chart = calculate_chart(birth)
    check = check_cusps(REFERENCE, kp_tables(chart), chart.metadata.julian_day_ut)
    assert check.at_printed_degrees == check.at_printed_time == ()
    assert check.at_birth == ((3, "SS", "JUP", "SAT"), (9, "SS", "JUP", "SAT"))
    assert check.printed_clock_spread == pytest.approx(0.944, abs=0.001)
    assert check.birth_clock_error < 0.001
    for clock, lord in (("13:36:59.52", "Jupiter"), ("13:36:59.53", "Saturn")):
        variant = birth.model_copy(update={"time_of_birth": time.fromisoformat(clock)})
        cusps = kp_tables(calculate_chart(variant)).cusps
        assert [(cusps[i].degree, cusps[i].ss) for i in (2, 8)] == [
            ("293°35′57″", lord), ("113°35′57″", lord),
        ]


@pytest.mark.parametrize(("day", "offset"), [
    (date(1900, 1, 1), 22.370833333333334), (date(1947, 8, 15), 23.035362196055935),
    (date(2000, 8, 27), 23.775688718173516), (date(2024, 2, 29), 24.10397426058219),
])
def test_published_date_convention(day, offset):
    assert kp_new_ayanamsa(day) == pytest.approx(offset, abs=1e-12, rel=0)


@pytest.mark.parametrize("tick", [122687, 317087])
def test_identical_display_on_either_side_of_benchmark_boundary(tick):
    boundary = tick / 1080
    left = kp_row(1, nextafter(boundary, 0), "")
    right = kp_row(1, boundary, "")
    assert (left.degree, left.ss, right.ss) == (right.degree, "Jupiter", "Saturn")
    assert absolute_dms(nextafter(360.0, 0)) == "000°00′00″"


def test_calculated_degrees_and_reference_disagreements_are_visible(private_reference):
    chart = calculate_chart(BirthData(**REFERENCE["birth"], ephemeris_policy="allow_moshier"))
    tables = kp_tables(chart)
    assert tables.node_model == "mean"
    assert tables.chart_id == project_snapshot(chart, datetime(2026, 12, 1, tzinfo=timezone.utc)).chart_id
    assert absolute_dms(tables.ayanamsa_degrees) == "023°46′32″"
    direct_cusps, _ = swe.houses_ex(chart.metadata.julian_day_ut, chart.input.latitude, chart.input.longitude, b"P", 0)
    mismatches = []
    for group in ("cusps", "planets"):
        actual = getattr(tables, group)
        source = tables.cusp_source if group == "cusps" else tables.planet_source
        assert source.audit_code == ("SIDEREAL_STANDARD" if group == "cusps" else "ASTRONOMY_COMPUTED")
        assert any(a.code == source.audit_code and a.status in ("DERIVED", "COMPUTED") for a in chart.audit)
        assert source.offset_sources == (("/metadata/ayanamsa_degrees", "/input/date_of_birth")
                                         if group == "cusps" else ("/input/date_of_birth",))
        assert list(map(str, [r.label for r in actual])) == list(REFERENCE[group])
        for row in actual:
            _, collection, index, field = row.source.split("/")
            entry = getattr(chart, collection)[int(index)]
            assert source.longitude_path.format(index=index) == row.source
            if group == "cusps":
                assert (entry.house, field) == (row.label, "longitude_sidereal")
            else:
                assert (entry.body, field) == (row.label, "longitude_tropical")
            printed, *lords = REFERENCE[group][str(row.label)]
            diff = abs((row.longitude - angle(printed) + 180) % 360 - 180) * 3600
            if group == "cusps":
                assert row.longitude == pytest.approx((direct_cusps[row.label - 1] - tables.ayanamsa_degrees) % 360, abs=2e-8, rel=0)
                assert diff < 25
            elif row.label in ("Uranus", "Neptune", "Pluto"):
                assert 250 < diff < 325
            elif row.label in ("Rahu", "Ketu"):
                assert diff < 4
            else:
                assert diff < 77
            for field, printed_lord in zip(("rash", "nak", "sub", "ss"), lords, strict=True):
                ours = getattr(row, field)
                if ours != LORDS[printed_lord]:
                    mismatches.append((row.label, field, ours, LORDS[printed_lord]))
    assert mismatches == [(3, "ss", "Saturn", "Jupiter"), (9, "ss", "Saturn", "Jupiter")]
    assert tables.planets[1].sub == "Moon"
    assert list(tables.cusps[0].columns("Cusp")) == ["Cusp", "Degree", "RASH", "NAK", "SUB", "SS"]
    archived = KPTables.model_validate(tables.model_dump(exclude={"chart_id", "cusp_source", "planet_source"}))
    assert archived.chart_id is None and archived.planets == tables.planets
    assert len(PdfReader(BytesIO(kp_pdf(archived))).pages) == 1


def test_api_respects_node_model_and_optional_bodies_and_handles_missing_cusps(pune_archive):
    client = TestClient(app)
    birth = pune_archive["snapshot"]["chart"]["input"]
    baseline = client.post("/v1/chart/kp", json=birth)
    assert baseline.status_code == 200
    mean = baseline.json()
    alternative = client.post("/v1/chart/kp", json={**birth, "node_model": "true", "include_outer_planets": False})
    assert alternative.status_code == 200
    true = alternative.json()
    assert len(true["planets"]) == 9 and true["cusps"] == mean["cusps"]
    assert mean["node_model"] == "mean" and true["node_model"] == "true"
    mean_rahu = next(p for p in mean["planets"] if p["label"] == "Rahu")
    true_rahu = next(p for p in true["planets"] if p["label"] == "Rahu")
    assert (mean_rahu["rash"], mean_rahu["ss"]) == ("Moon", "Venus")
    assert true_rahu["longitude"] - mean_rahu["longitude"] > 1
    chart = calculate_chart(BirthData(**birth))
    incomplete = chart.model_copy(update={"placidus_cusps": chart.placidus_cusps[:-1]})
    assert not kp_tables(incomplete).cusps and len(kp_tables(incomplete).planets) == 12


@pytest.mark.parametrize("latitude", [70, -70])
def test_polar_latitude_explains_why_placidus_is_unavailable(latitude, pune_archive):
    client = TestClient(app)
    birth = {**pune_archive["snapshot"]["chart"]["input"], "latitude": latitude}
    request = {"birth": birth, "as_of": "2026-12-01T00:00:00Z"}
    for path, payload in (("/v1/chart/kp", birth), ("/v1/chart/calculate", birth),
                          ("/v1/chart/snapshot", request), ("/v1/career/evidence", request),
                          ("/v1/career/guide", request), ("/v1/life/overview", request)):
        response = client.post(path, json=payload)
        assert response.status_code == 422
        assert "Placidus" in response.json()["detail"] and "latitude" in response.json()["detail"]


@pytest.mark.parametrize(("system", "diagnostic", "status"), [
    (b"P", "very close to polar circle, switched to Porphyry", 422),
    (b"P", "house calculation failed", 500),
    (b"O", "very close to polar circle, switched to Porphyry", 500),
    (b"S", "very close to polar circle, switched to Porphyry", 500),
])
def test_house_failure_response_depends_on_system_and_diagnostic(monkeypatch, pune_archive, system, diagnostic, status):
    houses = swe.houses_ex2

    def unavailable(jd, latitude, longitude, house_system, flags):
        if house_system == system:
            raise swe.Error(f"swisseph.houses_ex2: {diagnostic}")
        return houses(jd, latitude, longitude, house_system, flags)

    monkeypatch.setattr(swe, "houses_ex2", unavailable)
    birth = {**pune_archive["snapshot"]["chart"]["input"], "latitude": 66.5}
    response = TestClient(app).post("/v1/chart/kp", json=birth)
    assert response.status_code == status
    if status == 422:
        assert "Placidus" in response.json()["detail"] and "latitude" in response.json()["detail"]


def test_streamlit_import_and_download_fictional_pune_worksheet(tmp_path, monkeypatch, pune_archive):
    from test_private_library_ui import click, start_app

    monkeypatch.setenv("ASTAI_STORE_DIR", str(tmp_path / "device"))
    monkeypatch.delenv("ASTAI_EPHE_PATH", raising=False)
    monkeypatch.setenv("SE_EPHE_PATH", str(tmp_path))
    sample = Path(__file__).resolve().parents[1] / "docs/examples/birth-details.pdf"
    ui = start_app()
    ui.file_uploader[0].upload(sample.name, sample.read_bytes(), "application/pdf").run()
    assert ui.sidebar.text_input[0].value == "Pilot PDF"
    assert ui.date_input[0].value == date(2000, 2, 29) and ui.time_input[0].value == time(0, 0, 1)
    click(ui, "Confirm and calculate Kundali")
    tables = kp_tables(ui.session_state["astai_chart"])
    archived = kp_tables(ChartResponse.model_validate(pune_archive["snapshot"]["chart"]))
    assert archived.chart_id == pune_archive["snapshot"]["chart_id"]
    assert tables.chart_id == chart_identifier(ui.session_state["astai_chart"]) and tables.chart_id != archived.chart_id
    # Adding Kala Bala creates a new chart revision. Every KP value still replays exactly.
    assert tables.model_dump(exclude={"chart_id"}) == archived.model_dump(exclude={"chart_id"})
    assert tables.backend == "moshier"
    assert (tables.place_name, tables.latitude, tables.longitude) == ("Pune, Maharashtra, India", 18.5204, 73.8567)
    assert_kp_downloads(ui, tables, cusp=(1, ("211-12-25", "MAR", "JUP", "MAR", "VEN"), 0),
                        planet=("Sun", ("315-42-17", "SAT", "RAH", "VEN", "MON"), 0))


def test_streamlit_and_private_download_use_page_44_named_columns(private_reference, tmp_path, monkeypatch):
    from test_private_library_ui import click, start_app

    monkeypatch.setenv("ASTAI_STORE_DIR", str(tmp_path))
    sample = Path(__file__).resolve().parents[1] / REFERENCE["source_file"]
    pdf = sample.read_bytes()
    assert sha256(pdf).hexdigest() == REFERENCE["source_sha256"]
    report = PdfReader(BytesIO(pdf))
    birth_details = report.pages[REFERENCE["birth_page"] - 1].extract_text().splitlines()
    assert f"Obliquity {REFERENCE['printed_obliquity_dms']}" in birth_details
    lines = report.pages[REFERENCE["kp_page"] - 1].extract_text().splitlines()
    cusps = lines.index("Cusp Degree RASH NAK SUB SS") + 1
    planets = lines.index("Planet Degree RASH NAK SUB SS") + 1
    assert [s.split() for s in lines[cusps:cusps + 12]] == [[k, *v] for k, v in REFERENCE["cusps"].items()]
    for position, lords, (name, expected) in zip(
        lines[planets:planets + 12], lines[planets + 12:planets + 24], REFERENCE["planets"].items(), strict=True
    ):
        body, degree = position.split()
        assert body.removesuffix("[R]") == name and [degree, *lords.split()] == expected
    ui = start_app()
    ui.file_uploader[0].upload(sample.name, pdf, "application/pdf").run()
    birth = REFERENCE["birth"]
    assert ui.date_input[0].value == date.fromisoformat(birth["date_of_birth"])
    assert ui.time_input[0].value == time.fromisoformat(birth["time_of_birth"])
    next(box for box in ui.selectbox if box.label == "State / Union Territory").select("Maharashtra").run()
    next(box for box in ui.selectbox if box.label == "City / town").select("Enter an unlisted Indian city or town").run()
    assert next(box for box in ui.text_input if box.label == "Unlisted Indian city or town").value == "Saswad"
    ui.sidebar.text_input[0].input("KP column reference").run()
    click(ui, "Confirm and calculate Kundali")
    tables = kp_tables(ui.session_state["astai_chart"])
    assert tables.place_name == "Saswad, Maharashtra, India"
    assert tables.latitude == pytest.approx(birth["latitude"], rel=0, abs=1e-9)
    assert tables.longitude == birth["longitude"]
    assert datetime.fromisoformat(tables.utc_datetime) == datetime.fromisoformat(REFERENCE["printed_utc"])
    assert_kp_downloads(ui, tables, cusp=(4, REFERENCE["cusps"]["4"], 25),
                        planet=("Sun", REFERENCE["planets"]["Sun"], 77))


def assert_kp_downloads(ui, tables, *, cusp, planet):
    from test_private_library_ui import download

    assert any(tab.label == "KP system" for tab in ui.tabs)
    assert len(tables.cusps) == len(tables.planets) == 12
    assert download(ui, "Download KP tables (JSON)") == tables.model_dump(mode="json")
    link = next(m.value for m in ui.markdown if "Download KP tables (PDF)" in m.value)
    content = base64.b64decode(link.split("base64,")[1].split('"')[0])
    assert content == kp_pdf(tables)
    pages = PdfReader(BytesIO(content)).pages
    assert len(pages) == 1
    text = pages[0].extract_text()
    assert tables.place_name in text and "KP cuspal positions" in text and "KP planetary positions" in text
    assert "Pluto" in text
    assert tables.chart_id in text and "/input/date_of_birth" in text and "/metadata/ayanamsa_degrees" in text
    assert "SIDEREAL_STANDARD" in text and "ASTRONOMY_COMPUTED" in text
    lines = [line.split() for line in pages[0].extract_text(extraction_mode="layout").splitlines()]
    for label, rows, (identifier, expected, tolerance) in (("Cusp", tables.cusps, cusp),
                                                          ("Planet", tables.planets, planet)):
        headers = [label, "Degree", "RASH", "NAK", "SUB", "SS"]
        frame = next(d.value for d in ui.dataframe if list(d.value.columns) == headers)
        assert frame.to_dict("records") == [r.columns(label) for r in rows]
        screen_row = frame.loc[frame[label] == identifier].iloc[0]
        cells = next(row for row in lines[lines.index(headers) + 1:] if row[:1] == [str(identifier)])
        pdf_row = dict(zip(headers, cells, strict=True))
        printed, *lords = expected
        for row in (screen_row, pdf_row):
            assert [row[k] for k in headers[2:]] == [LORDS[k] for k in lords]
            dms = re.fullmatch(r"(\d{3})°(\d{2})['′](\d{2})[\"″]", row["Degree"])
            assert dms and angle("-".join(dms.groups())) == pytest.approx(angle(printed), abs=tolerance / 3600, rel=0)


@pytest.mark.skipif(not PRIVATE_OUTPUT_SUPPORTED, reason="Private benchmark writes require POSIX file operations")
def test_private_benchmark_outputs_preserve_existing_files(tmp_path):
    from evaluation.kp_reference import write_private_pdfs

    output = tmp_path / "private"
    previous_umask = os.umask(0o022)
    try:
        write_private_pdfs(output, b"fictional worksheet", b"fictional comparison")
    finally:
        os.umask(previous_umask)
    worksheet = output / "Saswad-KP-tables.pdf"
    comparison = output / "Saswad-KP-comparison.pdf"
    assert output.stat().st_mode & 0o777 == 0o700
    assert all(p.stat().st_mode & 0o777 == 0o600 for p in (worksheet, comparison))
    with pytest.raises(FileExistsError):
        write_private_pdfs(output, b"rerun", b"rerun")
    assert worksheet.read_bytes() == b"fictional worksheet" and comparison.read_bytes() == b"fictional comparison"
    worksheet.unlink()
    comparison.unlink()
    sentinel = tmp_path / "existing"
    sentinel.write_bytes(b"existing")
    comparison.symlink_to(sentinel)
    with pytest.raises(FileExistsError):
        write_private_pdfs(output, b"new", b"new")
    assert not worksheet.exists() and comparison.is_symlink() and sentinel.read_bytes() == b"existing"
    comparison.unlink()
    link = tmp_path / "link"
    link.symlink_to(output, target_is_directory=True)
    with pytest.raises(OSError):
        write_private_pdfs(link, b"new", b"new")
    output.chmod(0o755)
    with pytest.raises(PermissionError):
        write_private_pdfs(output, b"new", b"new")
    assert not list(output.iterdir())


def test_private_benchmark_requires_posix_before_creating_output(tmp_path, monkeypatch):
    from evaluation import kp_reference

    output = tmp_path / "benchmark"
    monkeypatch.setattr(kp_reference, "PRIVATE_OUTPUT_SUPPORTED", False)
    monkeypatch.setattr(sys, "argv", ["kp_reference.py", str(output)])
    with pytest.raises(OSError, match="requires POSIX"):
        kp_reference.main()
    with pytest.raises(OSError, match="requires POSIX"):
        kp_reference.write_private_pdfs(output, b"worksheet", b"comparison")
    assert not output.exists()


def test_moshier_worksheet_is_available_but_ineligible_for_pinned_comparison(tmp_path, monkeypatch, pune_archive):
    from evaluation.kp_reference import comparison_pdf

    monkeypatch.setenv("SE_EPHE_PATH", str(tmp_path))
    chart = calculate_chart(BirthData(**pune_archive["snapshot"]["chart"]["input"]))
    tables = kp_tables(chart)
    assert tables.backend == "moshier" and len(tables.planets) == 12
    with pytest.raises(ValueError, match="requires the pinned DE441"):
        comparison_pdf(REFERENCE, tables, chart.metadata.julian_day_ut)


@pytest.mark.skipif(not PRIVATE_OUTPUT_SUPPORTED, reason="Private benchmark writes require POSIX file operations")
def test_saswad_benchmark_checks_both_opened_files_before_writing(private_reference, tmp_path):
    configured = Path(os.environ.get("ASTAI_EPHE_PATH") or ".local/swiss-kp").resolve()
    files = [configured / name for name in ("sepl_18.se1", "semo_18.se1")]
    if not all(f.is_file() and sha256(f.read_bytes()).hexdigest() == identity.split()[-1]
               for f, identity in zip(files, REFERENCE["swiss_reference_files"], strict=True)):
        pytest.skip("Install the documented Saswad DE441 pair to replay the file-backed comparison")

    env = {**os.environ, "ASTAI_EPHE_PATH": str(configured), "SE_EPHE_PATH": str(configured)}
    output = tmp_path / "benchmark"
    output.mkdir(mode=0o700)
    command = [sys.executable, "evaluation/kp_reference.py", str(output)]
    subprocess.run(command, env=env, check=True)
    worksheet = PdfReader(output / "Saswad-KP-tables.pdf").pages
    assert len(worksheet) == 1
    chart_id = re.search(r"Source chart ([0-9a-f]{64})", worksheet[0].extract_text()).group(1)
    pages = PdfReader(output / "Saswad-KP-comparison.pdf").pages
    assert len(pages) == 3 and "94 of 96" in pages[1].extract_text()
    review = " ".join(pages[2].extract_text().split())
    for row in ("Saswad 48/48 46/48 48/48 0.94", "Delhi 48/48 47/48 47/48 5.29",
                "Agra 48/48 48/48 48/48 7.81"):
        assert row in review
    assert "AstroSage p. 44 293°35'41\" Jupiter 113°35'41\" Jupiter" in review
    assert "Cusp 6 · PDF 187°50'31\", SS Ketu · AstAI 187°49'36\", SS Mercury" in review
    for clock, lord in (("13:36:59.52", "Jupiter"), ("13:36:59.53", "Saturn")):
        assert f"{clock} 293°35'57\" {lord} 113°35'57\" {lord}" in review
    links = {item.get_object()["/A"]["/URI"] for item in pages[2].get("/Annots", [])}
    assert links == {"https://www.astrosage.com/pdf/vedic-report-en.pdf#page=109",
                     "https://www.hindikundli.com/pdf/vedic-report-en.pdf#page=94"}
    for page in (*worksheet, *pages):
        text = " ".join(page.extract_text().split())
        assert f"Source chart {chart_id}" in text and "Saswad · Birth 2000-08-27 13:37:00+05:30" in text
        assert "2000-08-27 08:07:00 UTC" in text and "Latitude 18.533333° · longitude 74.000000°" in text
    for page in pages:
        text = " ".join(page.extract_text().split())
        assert REFERENCE["source_file"] in text and REFERENCE["source_sha256"] in text
        assert f"Birth details page {REFERENCE['birth_page']}" in text and f"KP positions page {REFERENCE['kp_page']}" in text
    for page, label, printed, expected in (
        (pages[0], "3", "293°35'41\"", 23.0), (pages[0], "9", "113°35'41\"", 23.0),
        (pages[1], "Uranus", "294°31'37\"", -316.9),
    ):
        rows = (line.split() for line in page.extract_text(extraction_mode="layout").splitlines())
        row = next(cells for cells in rows if cells[:2] == [label, printed])
        assert row[3].startswith("+" if expected > 0 else "-")
        assert float(row[3]) == pytest.approx(expected, abs=0.5)

    alternate = tmp_path / "alternate"
    alternate.mkdir()
    env["SE_EPHE_PATH"] = str(alternate)
    rejected = tmp_path / "rejected"
    for changed in files:
        for f in files:
            data = bytearray(f.read_bytes())
            if f == changed:
                data[-1] ^= 1
            (alternate / f.name).write_bytes(data)
        result = subprocess.run([*command[:-1], str(rejected)], env=env, capture_output=True, text=True)
        assert result.returncode and "requires the pinned DE441" in result.stderr
        assert not rejected.exists()


def test_file_identity_is_portable_and_tracks_content(tmp_path, monkeypatch):
    from astai.engine.astronomy import _swiss_file_identities

    paths = [tmp_path / "sepl_18.se1", tmp_path / "semo_18.se1"]
    for file in paths:
        file.write_bytes(b"abc")
    monkeypatch.setattr(swe, "get_current_file_data", lambda n: (str(paths[n]), 0, 0, 441))
    hashes = _swiss_file_identities()
    assert hashes[0] == "sepl_18.se1 · DE441 · SHA-256 ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    assert hashes[1].startswith("semo_18.se1 · DE441")
    paths[0].write_bytes(b"abcd")
    assert _swiss_file_identities()[0] != hashes[0]
    paths[1].unlink()
    assert not _swiss_file_identities()
