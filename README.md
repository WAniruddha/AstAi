# AstAi

The local private pilot now opens both reader reports with North Indian D1 and D9 charts and places D10 beside the work reading. The first reader review covers one career decision and the life report’s work chapter. [Career guide](docs/examples/career-guide.pdf) · [Life overview](docs/examples/life-overview.pdf) · [Review steps and pilot status](docs/PRIVATE_PILOT.md)

For the local pilot's save, reopen, export and deletion workflow, see [Private report store](docs/PRIVATE_STORE.md).

The optional PDF intake opens a supported AstroSage natal panel for review before calculation. [Try it with a fictional PDF](docs/PDF_INTAKE.md)


AstAi is being built as a **deterministic, auditable Jyotisha calculation engine first**, with knowledge/RAG and LLM interpretation layered on top later.

## Calculator v0.5.1

v0.5.1 is a product-input and presentation hotfix on top of the v0.5 calculator engine.

### India-first birth input

The Streamlit calculator now asks normal users for:

- name
- date of birth
- time of birth, including seconds when known
- country (India in this product phase)
- State / Union Territory
- city / town from an offline starter gazetteer

Latitude and longitude are filled automatically from the selected city and shown as locked decimal-degree fields. An optional **Use exact birth coordinates** checkbox unlocks latitude, longitude and elevation for an authoritative override. The India-only UI constrains latitude to 6–38° N and longitude to 68–98° E, with six-decimal display precision. `Asia/Kolkata` is resolved automatically.

The starter catalog covers all 36 Indian States/UTs and more than 100 major population centres. This requires **no external geocoding API**. A later India gazetteer release can expand the local place catalog without changing the astronomical engine or `BirthData` contract.

### Date-input fix

The UI declares an explicit birth-date range from `01/01/1900` through the current date and displays dates as `DD/MM/YYYY`. This removes Streamlit's implicit ±10-year limit around the initial widget value.

### Automatic ephemeris mode

Normal users no longer select Swiss/JPL versus Moshier.

- If `ASTAI_EPHE_PATH` is configured, AstAi automatically uses `strict_swiss` production mode.
- If it is not configured, the local development UI automatically allows the audited Moshier fallback and reports the actual backend in chart metadata.

File-backed calculations identify the planetary and lunar files by name, JPL release and SHA-256 in the audit and KP worksheet. The Saswad benchmark uses two pinned Astrodienst DE441 files. [Files and reproduction](docs/ASTROSAGE_COMPATIBILITY.md)

### KP position tables

Open **Charts and periods → KP system** for the 12 Placidus cusps and selected planets. Both tables show absolute degree, RASH, NAK, SUB and SS. They use the published KP New date convention, the recorded birth time and the selected node model. Download the worksheet as PDF or JSON, or find it in the career and life technical annexes. The same structured rows are available from `POST /v1/chart/kp` with the existing birth input. [Saswad reference comparison](docs/ASTROSAGE_COMPATIBILITY.md)

Open **Significators** in the same tab to trace which planets signify each house and which houses each planet signifies. The worksheet shows the four direct levels, the combined lists and the links through Rahu and Ketu. It downloads as PDF or JSON and accepts the same birth input at `POST /v1/chart/kp/significators`. [Calculation method and reference checks](docs/KP_SIGNIFICATORS.md)

Open **Ruling planets** to set the consultation time and location. The five roles, sunrise and Rahu/Ketu links use the Swiss Krishnamurti convention. PDF and JSON downloads are available. The API is `POST /v1/chart/kp/ruling-planets`. [Consultation method and worked example](docs/KP_CONSULTATION.md)

Open **Career convergence** for the natal career cusp sub-lords, running Vimshottari period lords, and their matches to the consultation ruling planets. The worksheet shows supporting and conflicting house evidence and exports as PDF and JSON. [Career comparison and API](docs/KP_CAREER.md)

### Kala Bala

Open **Charts and periods → Divisions and strength → Kala Bala** to inspect the nine time-strength terms for each of the seven classical planets. The worksheet shows the actual sunrise, hour and Lahiri ingress times, and downloads as JSON. It is included in the regular chart API under `kala_bala`. [Formulas and reference comparison](docs/KALA_BALA.md)


### Product chart presentation

- `ASC (Ascendant)` is the first row in **Planetary positions**.
- **Star Lord**, **Sub Lord** and **Sub Sub Lord** use the displayed chart’s unrounded Lahiri sidereal longitude, including for the ascendant. Subdivisions start with their parent lord and follow Vimshottari proportions. An exact boundary belongs to the following interval. A sub crossing a sign boundary retains its full span. The career and life technical annexes include the positions table. [Subdivision reference tables](https://ftpmirror.your.org/pub/wikimedia/images/wikipedia/commons/7/7b/KRISHNAMURTHI_PADATHI_-_THE_SUB_SUBS.pdf)
- Uranus, Neptune and Pluto are always included by the Streamlit product as non-classical chart bodies and therefore propagate through D1, Bhava/Chalit and the divisional-chart placement tables.
- Traditional algorithms remain free to restrict themselves to their declared classical contributors; outer planets are not silently treated as classical planets.
- The D1 tab is labelled **Lagna (D1)**.
- D1 uses **Ex** for exalted, **Db** for debilitated, **R** for retrograde and **C** for combust. A planet can carry several markers. R uses negative longitude speed and is implicit for the mean lunar nodes. V3.1 K3 assigns the seven classical bodies their dignity, with exaltation in the first 3° of Taurus for the Moon and the first 15° of Virgo for Mercury. Under K5 a planet is combust at or inside its limit on the shorter arc from the Sun. The limits are Moon 12°, Mars 17°, Mercury 14° (12° retrograde), Jupiter 11°, Venus 10° (8° retrograde) and Saturn 15°. [AstAI calculation conventions, §3.1 and K3/K5](AC%20%20%20Z%2B%20%20%20V3.1%20%20%20Kundali%20Master%20Prompt%20V3.1%20%20%20261115%20%20%2011.md)
- The Moon-sign house is marked with `★` and the Ascendant/Lagna is stated in a small footnote below the D1 table.

## Calculator v0.5 capabilities

- Swiss Ephemeris integration with Lahiri sidereal mode
- historical IANA timezone handling with DST ambiguity/gap checks
- Sun through Saturn, Mean/True Rahu-Ketu, plus product-level Uranus/Neptune/Pluto placements
- exact Ascendant and Midheaven
- D1 Whole Sign houses
- Sripati Parashari Bhava/Chalit as a separate framework
- Placidus cusps in Lahiri and a separate KP New cusp and planet worksheet
- Nakshatra, Pada and Nakshatra Lord
- all 16 classical Shodashavarga charts
- Panchanga with sunrise/sunset
- Vimshottari MD/AD/PD and five-level birth timing path
- deterministic calculation fingerprint and audit metadata
- FastAPI endpoint and Streamlit calculation lab

## House frameworks

AstAi intentionally keeps these separate:

1. `whole_sign` — primary D1/Parashari Rashi framework.
2. `sripati` — Parashari Bhava/Chalit framework.
3. `placidus` — house cusps for the Lahiri positions and the KP New worksheet.

See [`docs/BHAVA_METHODS.md`](docs/BHAVA_METHODS.md), [`docs/VARGA_METHODS.md`](docs/VARGA_METHODS.md), [`docs/DASHA_METHODS.md`](docs/DASHA_METHODS.md), and [`docs/VALIDATION.md`](docs/VALIDATION.md).

## Run

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
streamlit run streamlit_app.py
```

On Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
streamlit run streamlit_app.py
```

FastAPI remains available separately:

```bash
uvicorn astai.api:app --reload
```

API docs: `http://127.0.0.1:8000/docs`

## Production ephemeris

For professional deployment:

```bash
export ASTAI_EPHE_PATH=/absolute/path/to/verified/swisseph/data
```

AstAi treats external astrology software as compatibility references, not astronomical truth. No LLM is allowed to invent planetary degrees, Vargas, cusps, Nakshatras, house placements or dasha dates.
