"""Session-only consultation controls and the ruling-planet worksheet."""

from datetime import datetime
from zoneinfo import ZoneInfo

import streamlit as st

from astai.engine import calculate_chart
from astai.engine.astronomy import EphemerisUnavailableError
from astai.kp_career import NET_RULE, SERVICE_RULE, career_convergence
from astai.kp_consultation import Consultation, RulingPlanets, ruling_planets
from astai.kp_pdf import career_convergence_pdf, ruling_planets_pdf
from astai.kp_significators import NODE_METHOD
from astai.models import ChartResponse
from astai.private_ui import download_json, inline_download, widget_key


def _consultation_input(chart: ChartResponse, chart_id: str) -> Consultation | None:
    birth = chart.input

    def key(name):
        return widget_key(f"consultation_{chart_id}_{name}")

    clock = key("local_datetime")
    if clock not in st.session_state:
        st.session_state[clock] = datetime.now(ZoneInfo(birth.timezone)).replace(tzinfo=None).isoformat(timespec="seconds")
    value = st.text_input("Consultation local date and time", key=clock, help="YYYY-MM-DDTHH:MM:SS in the selected time zone.")
    here = st.checkbox("Use the selected birthplace", value=True, key=key("birthplace"))
    if here:
        name, zone = birth.place_name, birth.timezone
        lat, lon, altitude = birth.latitude, birth.longitude, birth.elevation_m
        st.caption(f"{name or 'Birthplace'} · {zone} · {lat:.6f}°, {lon:.6f}° · {altitude:g} m")
    else:
        name = st.text_input("Consultation place name (optional)", key=key("place"))
        zone = st.text_input("Consultation time zone (IANA)", birth.timezone, key=key("zone"))
        left, right = st.columns(2)
        lat = left.number_input("Consultation latitude", -90.0, 90.0, birth.latitude, format="%.6f", key=key("lat"))
        lon = right.number_input("Consultation longitude", -180.0, 180.0, birth.longitude, format="%.6f", key=key("lon"))
        altitude = st.number_input("Consultation elevation (metres)", -500.0, 9000.0, birth.elevation_m, key=key("alt"))
    with st.expander("Daylight-saving clock changes"):
        fold = st.selectbox("Repeated local time", [None, 0, 1], key=key("fold"),
                            format_func=lambda opt: {None: "Require an unambiguous time", 0: "First occurrence",
                                                     1: "Second occurrence"}[opt])
    try:
        return Consultation(local_datetime=value, timezone=zone, place_name=name or None, latitude=lat, longitude=lon,
                            elevation_m=altitude, timezone_fold=fold, node_model=birth.node_model,
                            ephemeris_policy=birth.ephemeris_policy)
    except ValueError:
        st.info("Enter a local date and time such as 2025-01-06T07:00:00, and select its time zone.")
        return None


def consultation_worksheet(chart: ChartResponse, chart_id: str, stale: bool) -> RulingPlanets | None:
    saved_key = "kp_consultation_result"
    if stale:
        st.session_state.pop(saved_key, None)
        st.info("Recalculate the edited birth details to use this consultation.")
        return None
    request = _consultation_input(chart, chart_id)
    saved = st.session_state.get(saved_key)
    if saved and (saved[0] != chart_id or saved[1] != request):
        st.session_state.pop(saved_key)
        saved = None
    if st.button("Calculate ruling planets", disabled=request is None, key=widget_key("calculate_ruling_planets")):
        try:
            sheet = ruling_planets(calculate_chart(request.chart_input()))
        except (EphemerisUnavailableError, ValueError) as exc:
            st.error(str(exc))
            return None
        saved = (chart_id, request, sheet)
        st.session_state[saved_key] = saved
    if not saved:
        return None
    sheet = saved[2]
    st.caption(sheet.positions.birth_settings("Consultation"))
    st.caption(f"{sheet.timezone} · elevation {sheet.elevation_m:g} m · {sheet.positions.settings()}")
    for note in (*sheet.sunrise_notes(), *(d.description() for d in sheet.profile_differences), *sheet.omissions):
        st.write(note)
    st.dataframe([row.columns() for row in sheet.roles], hide_index=True)
    st.markdown("**Ruling planet node links**")
    st.caption(NODE_METHOD)
    if sheet.node_links:
        st.dataframe([link.columns() for link in sheet.node_links], hide_index=True)
    else:
        st.write("No representative links available for these roles.")
    inline_download("Download ruling planets (PDF)", "astai-ruling-planets.pdf", "application/pdf", ruling_planets_pdf(sheet))
    download_json("Download ruling planets (JSON)", "astai-ruling-planets.json", sheet.model_dump_json())
    return sheet


def career_worksheet(chart: ChartResponse, consultation: RulingPlanets | None) -> None:
    if consultation is None:
        st.info("Choose the time and place in Ruling planets and calculate the consultation to compare its career evidence.")
        return
    try:
        sheet = career_convergence(chart, consultation, st.session_state.get("astai_coordinate_source", "caller_supplied"))
    except (EphemerisUnavailableError, ValueError) as exc:
        st.error(str(exc))
        return
    st.write(sheet.summary())
    st.caption(SERVICE_RULE)
    st.caption(sheet.natal.positions.birth_settings())
    st.caption(f"{sheet.natal_timezone} · elevation {sheet.natal_elevation_m:g} m · {sheet.natal.positions.settings()}")
    st.caption(consultation.positions.birth_settings("Consultation"))
    st.caption(f"{consultation.timezone} · elevation {consultation.elevation_m:g} m · {consultation.positions.settings()}")
    for message in sheet.omissions:
        st.info(message)
    if sheet.cusps:
        st.subheader("Career cusp sub-lords")
        st.dataframe([r.columns() for r in sheet.cusps], hide_index=True)
    if sheet.periods:
        st.subheader("Period lords and ruling planets")
        st.caption(sheet.period_settings())
        st.dataframe([r.columns() for r in sheet.periods], hide_index=True)
        for row in sheet.periods:
            p = row.period
            st.caption(f"{p.level} {p.lord} · {p.start.isoformat()} to {p.end.isoformat()}")
    if sheet.ad_nets:
        with st.expander("Antardasha net house grouping (T3)"):
            st.caption(NET_RULE)
            st.dataframe([r.columns() for r in sheet.ad_nets], hide_index=True)
            for row in sheet.ad_nets:
                st.caption(f"{row.which} · {row.period.start.isoformat()} to {row.period.end.isoformat()}")
    if sheet.coverage_end:
        st.caption(f"Audited timeline coverage ends {sheet.coverage_end.isoformat()}.")
    st.write(f"**Event timing · {sheet.timing_status}**")
    st.write(sheet.timing_reason)
    st.caption(sheet.rule_note())
    inline_download("Download career convergence (PDF)", "astai-kp-career.pdf", "application/pdf", career_convergence_pdf(sheet))
    download_json("Download career convergence (JSON)", "astai-kp-career.json", sheet.model_dump_json())
