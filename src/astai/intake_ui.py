"""Optional PDF review and the shared India birthplace controls."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

import streamlit as st
from streamlit.runtime.scriptrunner import get_script_run_ctx

from astai.india_places import INDIA_PLACES, INDIA_TIMEZONE, IndiaPlace, india_states, places_for_state
from astai.pdf_intake import BirthPreview, IntakeError, MAX_BYTES, preview_pdf
from astai.private_ui import widget_key

UNLISTED = "Enter an unlisted Indian city or town"
LATITUDE_RANGE = (6.0, 38.0)
LONGITUDE_RANGE = (68.0, 98.0)


def intake_key(name: str) -> str:
    state = st.session_state
    epoch = state.get("birth_form_epoch")
    key = widget_key(f"{epoch}/{name}" if epoch else name)
    if not state.get("pdf_preview"):
        state["manual_form_keys"].append(key)
    return key


def finish_review(birth, coordinate_source) -> None:
    state = st.session_state
    state.pop("pdf_preview", None)
    state.pop("pre_import_form", None)
    state.pop("pdf_place_state", None)
    state["opened_birth"] = birth
    state["opened_coordinate_source"] = coordinate_source
    state["birth_form_epoch"] = uuid4().hex


def pdf_upload() -> None:
    state = st.session_state
    with st.expander("Import birth details", expanded=bool(state.get("pdf_preview") or state.get("pdf_error"))):
        if state.get("pdf_preview"):
            st.write("Review the source fields in the main pane. Correct the birth form below before confirming.")
            if st.button("Discard import and use manual entry"):
                epoch, inputs = state.pop("pre_import_form")
                state.pop("pdf_preview")
                state.pop("pdf_place_state", None)
                state["birth_form_epoch"] = epoch
                state.update(inputs)
                st.rerun()
            return
        if state.get("pdf_error"):
            st.warning(state["pdf_error"])
            if st.button("Continue with manual entry"):
                state.pop("pdf_error", None)
                st.rerun()
        upload = st.file_uploader(
            "AstroSage birth-details PDF", type=["pdf"], key=widget_key("pdf_upload/" + state.get("upload_epoch", "")),
            help="Text-based Basic Details panel, up to 5 MiB and 64 pages. The file is read locally.",
        )
        if upload is None:
            return
        try:
            if upload.size > MAX_BYTES:
                raise IntakeError("Choose a PDF of 5 MiB or less.")
            preview = preview_pdf(upload.getvalue())
            # Only the currently visible birth widgets are restored on discard,
            # including edits made since the last confirmed chart.
            inputs = {k: state[k] for k in state.get("manual_form_keys", ()) if k in state}
            state["pre_import_form"] = (state.get("birth_form_epoch"), inputs)
            state["pdf_preview"] = preview
            state["birth_form_epoch"] = uuid4().hex
            state.pop("pdf_error", None)
        except IntakeError as exc:
            state["pdf_error"] = str(exc)
        finally:
            # Closing the widget's BytesIO alone leaves Streamlit's session upload
            # manager holding the original. Release both before presenting a draft.
            ctx = get_script_run_ctx()
            if ctx is not None:
                ctx.uploaded_file_mgr.remove_file(ctx.session_id, upload.file_id)
            upload.close()
            state["upload_epoch"] = uuid4().hex
        st.rerun()


def show_sources(preview: BirthPreview) -> None:
    st.header("Review imported birth details")
    st.write("Compare the source cells with the editable birth form. Blank required fields need your choice.")
    rows = []
    for key, field in preview.fields.items():
        if not field.sources and key in ("ayanamsa", "houses", "node_model"):
            continue
        for cell in field.sources or [None]:
            rows.append({
                "Field": key.replace("_", " ").title(), "Page": cell.page if cell else None,
                "Source label": cell.label if cell else "", "Source cell": cell.snippet if cell else "",
                "Candidate value": cell.value if cell else "", "Candidate reason": cell.reason if cell else "",
                "Form suggestion": field.suggested or "", "Review": field.reason,
            })
    st.dataframe(rows, hide_index=True, use_container_width=True)
    st.caption("PDF time zone, ayanamsa, house and node settings are for comparison. "
               "AstAI uses the selected India time zone, Lahiri ayanamsa, Sripati Chalit and the form’s node setting.")


def compare_source_settings(preview: BirthPreview, dob, tob, node_model: str) -> None:
    source = preview.value("timezone")
    if source:
        local = datetime.combine(dob, tob, tzinfo=ZoneInfo(INDIA_TIMEZONE))
        offset = local.strftime("%z")
        chosen = f"UTC{offset[:3]}:{offset[3:5]}" + (f":{offset[5:]}" if len(offset) > 5 else "")
        st.text(f"PDF zone or offset: {source}. Selected: {INDIA_TIMEZONE} ({chosen} at the entered birth time).")
        if source not in (chosen, INDIA_TIMEZONE):
            st.warning("The PDF zone or offset differs from the selected zone or its historical offset. Check the birth time.")
    for field, selected in (("ayanamsa", "Lahiri"), ("houses", "Sripati"), ("node_model", node_model)):
        candidate = preview.value(field)
        if candidate and candidate.casefold() != selected.casefold():
            st.text(f"Different {field.replace('_', ' ')} settings. PDF: {candidate}. Selected: {selected}.")


@dataclass(frozen=True)
class Birthplace:
    label: str
    latitude: float
    longitude: float
    elevation: float
    source: str


def _catalog_place(raw: str) -> IndiaPlace | None:
    parts = [s.strip().casefold() for s in raw.split(",")]
    if parts[-1] == "india":
        parts.pop()
    matches = [p for p in INDIA_PLACES if parts in ([p.name.casefold()], [p.name.casefold(), p.state.casefold()])]
    return matches[0] if len(matches) == 1 else None


def _coordinate(preview: BirthPreview | None, name: str, low: float, high: float) -> float | None:
    raw = preview.value(name) if preview else None
    if raw is None:
        return None
    value = float(raw)
    return value if low <= value <= high else None


def birthplace_controls(preview, birth) -> Birthplace | None:
    st.subheader("Birth place")
    st.selectbox("Country", ["India"], disabled=True)
    raw = (preview.value("place") if preview else birth.place_name if birth else "") or ""
    known = _catalog_place(raw)
    saved_exact = bool(birth and st.session_state.get("opened_coordinate_source") == "manual_override")
    parts = [part.strip() for part in raw.split(",")]
    states = india_states()
    stated = next((s for s in states if len(parts) > 1 and s.casefold() == parts[1].casefold()), None)
    initial_state = known.state if known else stated
    if not initial_state and not preview:
        initial_state = "Maharashtra"
    state = st.selectbox("State / Union Territory", states, index=states.index(initial_state) if initial_state else None,
                         key=intake_key("birth_state"))
    if state is None:
        st.info("Select the verified Indian state. Use the unlisted-place option for a town outside the catalog.")
        return None
    places = {p.name: p for p in places_for_state(state)}
    options = [*places, UNLISTED]
    initial_city = known.name if known and known.state == state else None
    if saved_exact and stated == state and known is None:
        initial_city = UNLISTED
    choice = st.selectbox("City / town", options, index=options.index(initial_city) if initial_city else None,
                          key=intake_key(f"birth_place_{state}"))
    if choice is None:
        st.info("Choose a city or town to resolve the birth coordinates.")
        return None
    place = places.get(choice)
    if place:
        city = place.name
        st.caption(f"Selected: {place.label}\n\nCity reference point: {place.latitude:.6f}°, "
                   f"{place.longitude:.6f}° · {place.timezone}")
    else:
        city = st.text_input("Unlisted Indian city or town", value=parts[0], key=intake_key("custom_city")).strip()
        if not city or "," in city:
            st.info("Enter one city or town name and its exact coordinates.")
            return None
    label = f"{city}, {state}, India"
    saved_here = saved_exact and birth.place_name == label
    source_state = stated
    if preview and not known and not stated and raw:
        source_state = st.session_state.setdefault("pdf_place_state", state)
    source_here = bool(preview and (place == known if place else not known and raw and source_state == state))
    pdf_lat = _coordinate(preview, "latitude", *LATITUDE_RANGE)
    pdf_lon = _coordinate(preview, "longitude", *LONGITUDE_RANGE)
    has_source_coordinates = bool(preview and any(preview.fields[k].sources for k in ("latitude", "longitude")))
    exact = True if place is None else st.checkbox(
        "Use exact birth coordinates (optional)", value=saved_here,
        key=intake_key(f"exact_coordinates_{state}_{choice}"),
        help="Use the city reference point or confirm an exact latitude and longitude.",
    )
    if preview:
        if has_source_coordinates and (pdf_lat is None or pdf_lon is None):
            st.warning("The PDF has an incomplete, conflicting or out-of-range coordinate pair. Review the selected position.")
        if place is None and raw and (not source_here or city.casefold() != parts[0].casefold()):
            st.caption("The place differs from the PDF. Check both coordinates for the corrected birthplace.")
        st.caption("Exact coordinates are selected. Check both fields against the PDF." if exact else
                   "The city coordinates are selected. Enable exact coordinates to use or correct the PDF position.")
    if saved_here and exact:
        lat, lon = birth.latitude, birth.longitude
    elif exact and source_here and has_source_coordinates:
        lat, lon = pdf_lat, pdf_lon
    elif place:
        lat, lon = place.latitude, place.longitude
    else:
        lat, lon = None, None
    suffix = f"{state}_{choice}_{exact}"
    lat_key, lon_key = intake_key("latitude_" + suffix), intake_key("longitude_" + suffix)
    if exact and not source_here and (pdf_lat is not None or pdf_lon is not None):
        if st.button("Use coordinates from PDF", key=intake_key("apply_pdf_" + suffix)):
            if pdf_lat is not None:
                st.session_state[lat_key] = pdf_lat
            if pdf_lon is not None:
                st.session_state[lon_key] = pdf_lon
    lat_col, lon_col = st.columns(2)
    latitude = lat_col.number_input("Latitude", *LATITUDE_RANGE, value=lat, step=0.000001, format="%.6f",
                                    disabled=not exact, key=lat_key)
    longitude = lon_col.number_input("Longitude", *LONGITUDE_RANGE, value=lon, step=0.000001, format="%.6f",
                                     disabled=not exact, key=lon_key)
    elevation = st.number_input("Elevation (m, optional)", -50.0, 8600.0,
                                value=birth.elevation_m if saved_here and exact else 0.0, step=1.0,
                                format="%.1f", disabled=not exact, key=intake_key("elevation_" + suffix))
    if latitude is None or longitude is None:
        st.info("Enter both latitude and longitude before confirming this place.")
        return None
    source = "manual_override" if exact else "city_reference"
    st.text(f"Confirm on calculation: {label} · {latitude:.6f}°, {longitude:.6f}° · {elevation:g} m · "
            f"{INDIA_TIMEZONE} ({source.replace('_', ' ')}).")
    return Birthplace(label, latitude, longitude, elevation, source)
