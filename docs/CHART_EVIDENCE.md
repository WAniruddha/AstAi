# Career chart evidence v1

F1 starts from `77977d9` on `plan/career-first-release`. It ends at a downloadable calculation snapshot. The product UI accepts an alias, local birth date and time, and an Indian city qualified by state. The calculation button confirms the displayed location, coordinates, seconds and timezone. Selecting exact coordinates unlocks latitude, longitude and elevation. Switching it off restores the city defaults. Editing or clearing inputs keeps the last confirmed chart labeled in the results area.

## Use the snapshot

Run `uvicorn astai.api:app` and POST the following fictional request to `/v1/chart/snapshot`. The response model is available under `/docs`. API callers supply resolved coordinates. The Streamlit product resolves the city from its offline gazetteer.

```json
{
  "birth": {
    "name": "Pilot A",
    "date_of_birth": "2000-02-29",
    "time_of_birth": "00:00:01",
    "place_name": "Pune, Maharashtra, India",
    "latitude": 18.5204,
    "longitude": 73.8567,
    "timezone": "Asia/Kolkata",
    "ephemeris_policy": "allow_moshier"
  },
  "as_of": "2026-12-01T00:00:00Z"
}
```

Use the Career evidence tab to select the analysis instant and inspect houses, running periods, omitted capabilities and source facts. The download contains the confirmed birth details and the full chart. A missing or blank name/place, missing date/time, or offset-free analysis instant returns 422 on the snapshot endpoint. The older `POST /v1/chart/calculate` still accepts `BirthData`, including anonymous input, and returns `ChartResponse`.

## Joining facts to the calculator

- `chart_id` hashes the full calculated chart including input, engine metadata, actual results and audit. `snapshot_id` binds that chart revision to the projection version, UTC-normalized analysis instant and coordinate source. The same request and runtime replay the same IDs. A display-name edit creates a new chart revision with equivalent astronomical facts. Both IDs identify content and carry no authorization.
- Address a fact by (snapshot_id, fact key). Its sources are JSON pointers relative to the embedded `chart`. Resolve `audit_code` against `chart.audit`. Calculation fingerprint, backend, Swiss library version, timezone, profile and node model are available in the embedded input/metadata. For Swiss calculations with both opened files identified, the `EPHEMERIS_FILES` audit records their basenames, DE releases and SHA-256 digests. Moshier uses its built-in model. Older or otherwise unidentified file-backed charts retain the provenance recorded at calculation.
- `D1.H10` and `D10.H1/H6/H10` each give a sign, lord and list of occupants. Join the lord/body name to `D1.<body>.placement`, `D9.<body>.placement` and `D10.<body>.placement`. Occupants include supplementary bodies if calculated. The Ascendant has a separate placement. The lord uses the single-ruler convention in V3.1 Appendix K1, including Mars for Scorpio and Saturn for Aquarius. House numbering is Whole Sign from each chart's own Lagna.
- `D10.<body>.part_arc` is in degrees, in [0, 3). V3.1 §§E.4–E.5 and X4 specify the source sign degree less the part start, before display rounding. Aries 5°19′11″ lies in the second part, has a Taurus D10 placement and an arc of 2°19′11″. The existing calculator continues to expose its 0–30° normalized varga degree. The Ascendant uses the same 3° grid.
- Use `D1.SAV.<sign>` for raw, unreduced bindus. Join the D1 house's sign to the SAV fact. The twelve raw values must total 337. Comparing D10 house numbers directly with indexes into SAV would assign the wrong framework.
- `vimshottari.MD/AD/PD` select a nested running path at the supplied instant. Use [start,end), the stored year basis, and the declared coverage end. At a boundary the new period owns the instant. Missing coverage yields a reason under `omissions`. The five-level birth path stays in the chart.
- Admitted facts have status C. Omitted capabilities have status O and a reason. KP significators, aggregate and house strengths, Jaimini, D10 Dikpala, arbitrary-date SD/Prana and predictive career windows are outside this profile. The KP worksheet identifies its source by the same `chart_id`. Each row’s `source` points to its unrounded input longitude. The group’s `cusp_source` or `planet_source` supplies the offset inputs and audit code. Both use the local birth date for KP New. Cusps also use the recorded Lahiri offset to recover tropical Placidus geometry. The career rule catalogue does not consume these rows. New projections use a versioned snapshot identity so older saved evidence can still be reopened. A missing optional gate leaves the other verified facts usable. Consult [the method inventory](plan/coverage.md) before extending the schema.

## Reproduce the evidence

Run `python -m pytest -q tests/test_chart_snapshot.py tests/test_snapshot_ui.py` for the F1 scenarios. These cover API replay, the legacy route, missing fields, location confirmation and override, stale results, an MD/AD/PD transition, partial coverage, exact varga boundaries, and the uploaded stage report's D10 comparison. The sample comparison uses the coordinates on page 1 and the values on page 8; its Chalit settings differ from AstAI. The independent arc oracle uses V3.1 Appendix X4 and adjacent representable floats around 3°.

Run `python tests/synthetic/chart_inputs.py` in the installed environment to emit 100 fictional JSON Lines requests. Seed 1701 fixes aliases, places, civil dates and times. This set checks coverage and invariants; independently sourced expected values live in the reference tests. Production strict ephemeris behavior requires verified data in `ASTAI_EPHE_PATH`.
