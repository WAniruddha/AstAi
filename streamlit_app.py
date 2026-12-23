from __future__ import annotations

from datetime import date, datetime, time, timezone

import streamlit as st

from astai.career_ledger import build_career_packet
from astai.career_rules import RULES
from astai.engine import calculate_chart
from astai.evidence import ProductBirthData
from astai.chart_explorer import audited, diagrams, enabled_views
from astai.chart_ui import chart_image, show_diagram
from astai.kala_ui import kala_worksheet
from astai.kp import KP_KEY, kp_tables
from astai.kp_pdf import kp_pdf, kp_significators_pdf
from astai.kp_significators import DIRECT_METHOD, NODE_METHOD, kp_significators
from astai.kp_ui import career_worksheet, consultation_worksheet
from astai.life_ui import life_overview, period_drilldown
from astai.guide_ui import career_guide
from astai.models import ChartResponse
from astai.private_ui import current_snapshot, download_json, inline_download, library, session_guard, widget_key
from astai.storage_config import storage_config, storage_directory
from astai.india_places import INDIA_TIMEZONE
from astai.intake_ui import birthplace_controls, compare_source_settings, finish_review, intake_key, pdf_upload, show_sources
from astai.presentation import D1_MOTION_NOTE, SUB_LORD_METHOD, combustion_note, lagna_house_rows, natal_positions, planetary_position_rows
from astai.product_inputs import (
    D7_METHOD_OPTIONS,
    birth_date_bounds,
    calculation_request_signature,
    d7_profile_from_label,
    d7_profile_label,
    resolve_ephemeris_runtime,
)

st.set_page_config(page_title="AstAi Calculator", page_icon="🪐", layout="wide")
private_config = storage_config()
private_directory = storage_directory()
session_guard(private_directory, private_config)
open_chart = st.session_state.get("astai_chart")
if open_chart is not None and not isinstance(open_chart, ChartResponse):
    # A live tab can retain a chart from the previous model class across a server update.
    st.session_state["astai_chart"] = ChartResponse.model_validate_json(open_chart.model_dump_json())
st.title("AstAi · Professional Kundali Calculator Lab")
st.caption(
    "India-first birth input. Deterministic calculation remains separate from interpretation and LLM reasoning."
)

runtime = resolve_ephemeris_runtime()
min_dob, max_dob = birth_date_bounds()


def _birth_controls() -> None:
    """Render the confirmed product intake."""

    # The initial values belong to this opening of the form. Streamlit keeps subsequent
    # edits in the widgets until another revision is opened or the session is cleared.
    preview = st.session_state.get("pdf_preview")
    birth = None if preview else st.session_state.get("opened_birth")
    name_default = (birth.name or "") if birth else ""
    dob_default = birth.date_of_birth if birth else None
    time_default = birth.time_of_birth if birth else None
    if preview:
        name_default = preview.value("name") or ""
        raw_date, raw_time = preview.value("date_of_birth"), preview.value("time_of_birth")
        dob_default = date.fromisoformat(raw_date) if raw_date else None
        time_default = time.fromisoformat(raw_time) if raw_time else None

    st.header("Birth details")
    name = st.text_input("Name", value=name_default, key=intake_key("birth_name"))
    dob = st.date_input(
        "Date of birth", key=intake_key("birth_date"),
        value=dob_default if dob_default and min_dob <= dob_default <= max_dob else None,
        min_value=min_dob,
        max_value=max_dob,
        format="DD/MM/YYYY",
        help=f"Supported range: {min_dob:%d/%m/%Y} to {max_dob:%d/%m/%Y}.",
    )
    tob = st.time_input(
        "Time of birth", key=intake_key("birth_time"),
        value=time_default,
        step=1,
        help="Enter the recorded birth time as accurately as available, including seconds when known.",
    )

    stored_chart = st.session_state.get("astai_chart")
    place = birthplace_controls(preview, birth)
    if place is None:
        st.session_state["astai_draft_signature"] = None
        if stored_chart is not None:
            st.warning("Birth place is incomplete. The displayed chart is the last confirmed calculation.")
        return
    coordinate_source = place.source

    with st.expander("Advanced calculation settings"):
        st.caption("Most users can leave these settings unchanged.")
        node_model = st.selectbox(
            "Rahu / Ketu model",
            ["mean", "true"],
            index=1 if birth and birth.node_model == "true" else 0,
            key=intake_key("node_model"),
            help=(
                "Mean and True Rahu/Ketu are different node models. "
                "Changing this setting requires recalculation."
            ),
        )
        d7_labels = [label for label, _ in D7_METHOD_OPTIONS]
        d7_method_label = st.selectbox(
            "D7 (Saptamsa) method",
            d7_labels,
            index=d7_labels.index(d7_profile_label(birth.varga_profile)) if birth else 0,
            key=intake_key("d7_method"),
            help=(
                "This affects D7 only. D1, D2, D9, D10 and the other Vargas "
                "remain on the frozen AstAi/Parashari formulas."
            ),
        )
        varga_profile = d7_profile_from_label(d7_method_label)
        birth_time_uncertainty = st.number_input(
            "Birth-time uncertainty ± seconds (optional)",
            min_value=0.0, key=intake_key("time_uncertainty"),
            value=birth.birth_time_uncertainty_seconds if birth else None,
            step=1.0,
        )
        st.text_input("Parashari Bhava / Chalit", value="Sripati", disabled=True)
        st.text_input("Timezone", value=INDIA_TIMEZONE, disabled=True)
        st.caption(
            "Uranus, Neptune and Pluto are always included as non-classical chart bodies. "
            "Traditional algorithms remain restricted to declared classical contributors."
        )
        st.caption(f"Runtime: {runtime.mode}. Ephemeris policy is selected automatically.")

    if not name.strip() or dob is None or tob is None:
        st.session_state["astai_draft_signature"] = None
        st.info("Enter a name or alias, date of birth and recorded time to calculate.")
        if stored_chart is not None:
            st.warning("Birth details are incomplete. The displayed chart is the last confirmed calculation.")
        return

    st.caption(f"Birth details to confirm: {name.strip()} · {dob:%d/%m/%Y} · {tob:%H:%M:%S}")
    if preview:
        compare_source_settings(preview, dob, tob, node_model)
    current_request = ProductBirthData(
        name=name,
        place_name=place.label,
        date_of_birth=dob,
        time_of_birth=tob,
        latitude=place.latitude,
        longitude=place.longitude,
        elevation_m=place.elevation,
        timezone=INDIA_TIMEZONE,
        node_model=node_model,
        bhava_method="sripati",
        varga_profile=varga_profile,
        birth_time_uncertainty_seconds=birth_time_uncertainty,
        include_outer_planets=True,
        ephemeris_policy=runtime.policy,
    )
    current_signature = (calculation_request_signature(current_request), coordinate_source)
    st.session_state["astai_draft_signature"] = None if preview else current_signature

    stored_signature = st.session_state.get("astai_chart_request_signature")
    if stored_chart is not None and stored_signature != current_signature:
        st.warning(
            "Changes are staged; the chart on the right is still the last calculated result. "
            "Click **Recalculate Kundali** to apply them."
        )

    button_label = "Recalculate Kundali" if stored_chart is not None else "Calculate Kundali"
    if preview:
        button_label = "Confirm and calculate Kundali"
    if st.button(button_label, type="primary", use_container_width=True):
        try:
            with st.spinner("Calculating Kundali…"):
                calculated_chart = calculate_chart(current_request)
        except Exception:
            st.error("Calculation failed. Check the confirmed inputs and ephemeris settings.")
        else:
            if (stored_signature != current_signature or stored_chart is None
                    or stored_chart.model_dump(mode="json") != calculated_chart.model_dump(mode="json")):
                st.session_state.pop("session_guides", None)
                st.session_state.pop("session_life", None)
                st.session_state.pop("private_open_run", None)
                st.session_state.pop("private_snapshot", None)
            st.session_state["astai_chart"] = calculated_chart
            st.session_state["astai_coordinate_source"] = coordinate_source
            st.session_state["astai_chart_request_signature"] = current_signature
            if preview:
                finish_review(current_request, coordinate_source)
            # Only an actual calculation refreshes the full result area.
            st.rerun()


with st.sidebar:
    pdf_upload()
    if not st.session_state.get("pdf_preview"):
        st.session_state["manual_form_keys"] = []
    _birth_controls()
    if st.session_state.get("astai_chart") is not None:
        st.session_state.setdefault(widget_key("astai_analysis_time"), datetime.now(timezone.utc).isoformat(timespec="seconds"))
    library(private_directory, private_config)

if st.session_state.get("pdf_preview"):
    show_sources(st.session_state["pdf_preview"])

if runtime.mode == "development":
    st.info(runtime.user_message)
else:
    st.success(runtime.user_message)

chart = st.session_state.get("astai_chart")
if chart is None:
    st.info("Enter the birth details in the sidebar, choose the Indian birth place, then calculate.")
    st.stop()

m1, m2, m3, m4 = st.columns(4)
m1.metric("Ascendant", f"{chart.ascendant.sign} {chart.ascendant.dms.text}")
m2.metric(
    "Moon",
    f"{chart.panchanga.moon_rashi} · {chart.panchanga.moon_nakshatra}-{chart.panchanga.moon_pada}",
)
m3.metric("Lahiri ayanamsa", f"{chart.metadata.ayanamsa_degrees:.8f}°")
m4.metric("Backend", chart.metadata.actual_ephemeris_backend.upper())
st.caption(
    f"Calculated for {chart.input.name} · {chart.input.date_of_birth} · {chart.input.time_of_birth} · {chart.input.place_name} · "
    f"lat {chart.input.latitude:.6f}°, lon {chart.input.longitude:.6f}° · "
    f"{chart.input.timezone}"
)
st.caption(
    f"Calculated settings: {chart.input.node_model.title()} Rahu/Ketu · "
    f"D7 method: {d7_profile_label(chart.input.varga_profile)}."
)

st.text_input("Analysis instant (ISO 8601 with UTC offset)", key=widget_key("astai_analysis_time"))
try:
    snapshot = current_snapshot()
except ValueError:
    snapshot = None
if snapshot:
    st.caption(f"Calculation {snapshot.chart_id} · snapshot {snapshot.snapshot_id[:12]} · {snapshot.as_of.isoformat()}")
else:
    st.info("A report needs a valid analysis instant with a UTC offset and an audited natal calculation.")
career_tab, life_tab, explorer_tab = st.tabs(["Career guide", "Life overview", "Charts and periods"])
with career_tab:
    guide_tab, evidence_tab = st.tabs(["Guide", "Career evidence"])


def _render_positions():
    st.caption(SUB_LORD_METHOD)
    st.dataframe(
        planetary_position_rows(chart),
        use_container_width=True,
        hide_index=True,
    )

def _render_d1():
    st.subheader("Lagna (D1) · Whole Sign")
    for diagram in diagrams(chart, snapshot.omissions if snapshot else (), codes=("D1",)):
        chart_image(diagram)
        note = combustion_note(natal_positions(chart)) if diagram.planet_markers is not None else ""
        if note:
            st.caption(note)
    st.caption("Primary Parashari Rashi framework. This is intentionally separate from Bhava/Chalit.")
    st.caption(D1_MOTION_NOTE)
    st.dataframe(
        lagna_house_rows(chart),
        use_container_width=True,
        hide_index=True,
    )
    moon = next((p for p in chart.planets if p.body == "Moon"), None)
    st.caption(
        f"Ascendant (Lagna): {chart.ascendant.sign} {chart.ascendant.dms.text}. "
        + (f"★ marks the Moon sign (Chandra Rashi): {moon.sign}." if moon else "Moon position unavailable.")
    )

def _render_bhava():
    b = chart.bhava_chalit
    st.caption(
        f"Methodology: {b.methodology}. Planet signs do not change; only Bhava house membership can shift. "
        f"Swiss Sripati cross-check max delta: {b.swiss_sripati_crosscheck_max_arcseconds:.6g} arcsec."
    )
    st.subheader("Bhava Madhya and Sandhi")
    st.dataframe(
        [
            {
                "Bhava": h.house,
                "Start Sandhi": f"{h.start_sign} {h.start_dms.text}",
                "Bhava Madhya": f"{h.madhya_sign} {h.madhya_dms.text}",
                "End Sandhi": f"{h.end_sign} {h.end_dms.text}",
                "Span °": round(h.span_degrees, 8),
                "Planets": ", ".join(h.planets) if h.planets else "—",
            }
            for h in b.houses
        ],
        use_container_width=True,
        hide_index=True,
    )
    st.subheader("Chalit house shifts")
    st.dataframe(
        [
            {
                "Body": p.body,
                "Rashi sign": p.rasi_sign,
                "Whole-sign house": p.rasi_house,
                "Bhava house": p.bhava_house,
                "Shifted": p.shifted,
            }
            for p in b.placements
        ],
        use_container_width=True,
        hide_index=True,
    )


def _render_varga_panel() -> None:
    current_chart = st.session_state.get("astai_chart")
    if current_chart is None:
        return
    charts = {d.code:d for d in diagrams(current_chart, snapshot.omissions if snapshot else ())}
    codes = list(charts)
    if not codes:
        st.info("This calculation has no audited divisional placements.")
        return
    if st.session_state.get("selected_varga_code") not in codes:
        st.session_state["selected_varga_code"] = "D9" if "D9" in codes else codes[0]
    selected_code = st.selectbox(
        "Select divisional chart",
        codes,
        key="selected_varga_code",
    )
    varga = next(v for v in current_chart.shodashavarga if v.varga == selected_code)
    st.subheader(f"{varga.varga} · {varga.name} · Ascendant {varga.ascendant_sign}")
    st.caption(f"Methodology: {varga.methodology}")
    show_diagram(charts[selected_code])
    if selected_code == "D7":
        st.caption(
            f"Calculated D7 profile: {d7_profile_label(current_chart.input.varga_profile)}. "
            "The AstroSage compatibility option affects D7 only."
        )
    if varga.sensitivity_note:
        st.warning(varga.sensitivity_note)
    st.dataframe(
        [
            {
                "Body": p.body,
                "Sign": p.sign,
                "House": p.house,
                "Amsa": p.amsa_index,
                "Varga degree": p.dms.text,
                "Nearest source boundary (arcmin)": round(p.boundary_distance_arcminutes, 4),
            }
            for p in varga.placements
        ],
        use_container_width=True,
        hide_index=True,
    )




def _render_ashtakavarga_panel() -> None:
    current_chart = st.session_state.get("astai_chart")
    if current_chart is None:
        return

    av = current_chart.ashtakavarga
    reductions = av.reductions if audited(current_chart, "ASHTAKAVARGA_REDUCTIONS") else None
    st.caption(
        f"Raw methodology: {av.methodology} · status: {av.reduction_status}. "
        "The raw BAV/SAV layer is preserved exactly; reductions are shown as separate audited stages."
    )

    st.subheader("Sarvashtakavarga (SAV) · raw")
    st.dataframe(
        [
            {"Sign": sign, "SAV points": points}
            for sign, points in zip(av.sign_order, av.sarva_points_by_sign)
        ],
        use_container_width=True,
        hide_index=True,
    )
    st.metric("Raw SAV total", av.sarva_total)
    st.caption(
        "AstAi does not invent a reduced SAV here. Trikona and Ekadhipatya are retained as planetary BAV reduction stages."
    )

    planets = [bav.planet for bav in av.bhinna]
    if not planets:
        st.info("No planetary BAV rows are available.")
        return
    if st.session_state.get("selected_bav_planet") not in planets:
        st.session_state["selected_bav_planet"] = planets[0]
    selected_planet = st.selectbox(
        "Select Bhinnashtakavarga",
        planets,
        key="selected_bav_planet",
    )
    bav = next(item for item in av.bhinna if item.planet == selected_planet)

    reduced = None
    if reductions is not None:
        reduced = next(
            (item for item in reductions.bhinna if item.planet == selected_planet), None
        )

    stage_options = ["Raw"]
    if reduced is not None:
        stage_options.extend(["After Trikona", "After Ekadhipatya"])
    if st.session_state.get("selected_bav_stage") not in stage_options:
        st.session_state["selected_bav_stage"] = "Raw"
    selected_stage = st.selectbox(
        "Reduction stage",
        stage_options,
        key="selected_bav_stage",
    )

    if selected_stage == "After Trikona" and reduced is not None:
        stage_values = reduced.trikona_points_by_sign
        stage_method = "Trikona Shodhana"
    elif selected_stage == "After Ekadhipatya" and reduced is not None:
        stage_values = reduced.ekadhipatya_points_by_sign
        stage_method = "Ekadhipatya Shodhana"
    else:
        stage_values = bav.points_by_sign
        stage_method = "Raw / unreduced"

    st.subheader(f"{selected_planet} BAV · {stage_method}")
    st.dataframe(
        [
            {"Sign": sign, "Points": points}
            for sign, points in zip(av.sign_order, stage_values)
        ],
        use_container_width=True,
        hide_index=True,
    )
    st.metric("Stage total", sum(stage_values))

    if reductions is not None:
        st.caption(
            f"Reduction methodology: {reductions.methodology}. {reductions.occupancy_semantics}"
        )

    with st.expander("Raw Prastara contribution matrix"):
        st.caption(av.point_semantics)
        st.dataframe(
            [
                {
                    "Contributor": row.contributor,
                    **{
                        sign: point
                        for sign, point in zip(av.sign_order, row.points_by_sign)
                    },
                    "Total": row.total,
                }
                for row in bav.prastara
            ],
            use_container_width=True,
            hide_index=True,
        )
        st.caption(
            "Prastara belongs to the raw BAV layer. Classical contributors are Sun through Saturn plus Ascendant/Lagna."
        )

    if reductions is None:
        st.info("Reduction data is unavailable in this chart payload.")
        return

    st.subheader("Shodhya Pinda")
    profile_labels = {
        "AstAi standard · BPHS parenthetical": "bphs_parenthetical_v1",
        "Legacy/vendor compatibility · Virgo=5": "legacy_virgo5_v1",
    }
    available_profiles = {profile.profile: profile for profile in reductions.pinda_profiles}
    selectable_labels = [
        label for label, profile_id in profile_labels.items() if profile_id in available_profiles
    ]
    if not selectable_labels:
        st.info("No supported Pinda profile is available.")
        return
    selected_profile_label = st.selectbox(
        "Pinda multiplier profile",
        selectable_labels,
        key="selected_pinda_profile_label",
    )
    profile_id = profile_labels[selected_profile_label]
    profile = available_profiles[profile_id]

    if profile_id == reductions.standard_pinda_profile:
        st.caption(
            f"Profile: {profile_id} · AstAi Standard. Multiplier choice is explicit because source traditions differ."
        )
    else:
        st.warning(
            f"Profile: {profile_id}. This is a compatibility/reference profile, not AstAi Standard."
        )

    st.dataframe(
        [
            {
                "Planet": result.planet,
                "Rasi Pinda": result.rasi_pinda,
                "Graha Pinda": result.graha_pinda,
                "Shodhya Pinda": result.shodhya_pinda,
            }
            for result in profile.results
        ],
        use_container_width=True,
        hide_index=True,
    )

    selected_pinda = next(
        (result for result in profile.results if result.planet == selected_planet), None
    )
    if selected_pinda is None:
        st.info("No Pinda row is available for this planet.")
        return
    p1, p2, p3 = st.columns(3)
    p1.metric(f"{selected_planet} Rasi Pinda", selected_pinda.rasi_pinda)
    p2.metric(f"{selected_planet} Graha Pinda", selected_pinda.graha_pinda)
    p3.metric(f"{selected_planet} Shodhya Pinda", selected_pinda.shodhya_pinda)

    with st.expander("Pinda multiplier tables"):
        st.dataframe(
            [
                {"Sign": sign, "Rasi multiplier": multiplier}
                for sign, multiplier in zip(
                    av.sign_order, profile.rasi_multipliers, strict=True
                )
            ],
            use_container_width=True,
            hide_index=True,
        )
        st.dataframe(
            [
                {"Planet": planet, "Graha multiplier": multiplier}
                for planet, multiplier in profile.graha_multipliers.items()
            ],
            use_container_width=True,
            hide_index=True,
        )



def _render_panchanga():
    p = chart.panchanga
    c1, c2, c3 = st.columns(3)
    c1.metric("Vara (weekday)", p.weekday)
    c2.metric("Sunrise", p.sunrise_local.strftime("%H:%M:%S") if p.sunrise_local else "Unavailable")
    c3.metric("Sunset", p.sunset_local.strftime("%H:%M:%S") if p.sunset_local else "Unavailable")
    st.subheader("Panchanga details")
    st.dataframe(
        [
            {"Element": "Tithi", "Value": f"{p.paksha} {p.tithi_name}"},
            {"Element": "Karana", "Value": p.karana},
            {"Element": "Yoga", "Value": p.yoga_name},
            {"Element": "Moon Rashi", "Value": p.moon_rashi},
            {"Element": "Moon Nakshatra", "Value": f"{p.moon_nakshatra}-{p.moon_pada}"},
            {"Element": "Civil weekday", "Value": p.civil_weekday},
            {
                "Element": "Birth before sunrise",
                "Value": (
                    "Yes"
                    if p.birth_before_sunrise is True
                    else "No"
                    if p.birth_before_sunrise is False
                    else "Unknown"
                ),
            },
        ],
        use_container_width=True,
        hide_index=True,
    )
    st.caption(
        "This tab currently reports Vara, Tithi, Karana, Yoga, Moon Rashi and Moon Nakshatra. "
        "Additional classifications will be added only when their methodology is explicitly frozen."
    )

def _render_dasha():
    dasha = chart.vimshottari
    st.caption(f"{dasha.methodology} · {dasha.year_days:g} days per year · start inclusive, end exclusive · {chart.input.timezone}")
    period_drilldown(chart, snapshot.snapshot_id if snapshot else chart.metadata.calculation_fingerprint,
                     snapshot.as_of if snapshot else None)
    balance = dasha.balance_at_birth
    st.info(
        f"Balance at birth: {balance.lord} {balance.years}Y {balance.months}M {balance.days}D · "
        f"calendar year basis {dasha.year_days} days"
    )
    st.subheader("Birth timing path")
    st.dataframe(
        [
            {
                "Level": d.level,
                "Lord": d.lord,
                "Parent path": " / ".join(d.parent_path) if d.parent_path else "—",
                "Start": d.start,
                "End": d.end,
            }
            for d in dasha.birth_timing_path
        ],
        use_container_width=True,
        hide_index=True,
    )
    st.subheader("Mahadashas")
    st.dataframe(
        [
            {
                "Lord": d.lord,
                "Start": d.start,
                "Theoretical start": d.theoretical_start,
                "End": d.end,
                "Partial at birth": d.partial_at_birth,
            }
            for d in dasha.mahadashas
        ],
        use_container_width=True,
        hide_index=True,
    )
    with st.expander("Antardashas"):
        st.dataframe(
            [
                {
                    "MD": d.parent_path[0] if d.parent_path else None,
                    "AD": d.lord,
                    "Start": d.start,
                    "End": d.end,
                    "Partial at birth": d.partial_at_birth,
                }
                for d in dasha.antardashas
            ],
            use_container_width=True,
            hide_index=True,
        )
    with st.expander("Pratyantardashas"):
        st.dataframe(
            [
                {
                    "MD": d.parent_path[0] if len(d.parent_path) > 0 else None,
                    "AD": d.parent_path[1] if len(d.parent_path) > 1 else None,
                    "PD": d.lord,
                    "Start": d.start,
                    "End": d.end,
                    "Partial at birth": d.partial_at_birth,
                }
                for d in dasha.pratyantardashas
            ],
            use_container_width=True,
            hide_index=True,
        )

def _render_cusps():
    st.caption(
        "This table uses Lahiri. Open KP system for the KP New cuspal and planetary tables."
    )
    st.dataframe(
        [
            {
                "House": c.house,
                "Sign": c.sign,
                "DMS": c.dms.text,
                "Longitude": round(c.longitude_sidereal, 9),
            }
            for c in chart.placidus_cusps
        ],
        use_container_width=True,
        hide_index=True,
    )

def _render_kp_positions(tables, stale):
    st.write(KP_KEY)
    for title, label, rows in (("KP cuspal positions", "Cusp", tables.cusps),
                               ("KP planetary positions", "Planet", tables.planets)):
        st.subheader(title)
        if rows:
            st.dataframe([row.columns(label) for row in rows], hide_index=True,
                         height=(len(rows) + 1) * 35 + 4)
        else:
            st.info("The source chart has no complete audited table for this group.")
    if not stale:
        inline_download("Download KP tables (PDF)", "astai-kp-positions.pdf", "application/pdf", kp_pdf(tables))
        download_json("Download KP tables (JSON)", "astai-kp-positions.json", tables.model_dump_json())


def _render_kp_significators(tables, stale):
    sheet = kp_significators(tables)
    if sheet.omission:
        st.info(sheet.omission)
        return
    st.caption(DIRECT_METHOD)
    st.subheader("Significators of houses")
    st.dataframe([row.columns() for row in sheet.houses], hide_index=True, height=(len(sheet.houses) + 1) * 35 + 4)
    st.subheader("Planet signification")
    st.dataframe([row.columns() for row in sheet.planets], hide_index=True, height=(len(sheet.planets) + 1) * 35 + 4)
    st.caption(sheet.self_significator_note())
    with st.expander("Rahu and Ketu representatives"):
        st.caption(NODE_METHOD)
        st.dataframe([row.columns() for row in sheet.node_links], hide_index=True)
    if not stale:
        inline_download("Download KP significators (PDF)", "astai-kp-significators.pdf",
                        "application/pdf", kp_significators_pdf(sheet))
        download_json("Download KP significators (JSON)", "astai-kp-significators.json", sheet.model_dump_json())


def _render_kp():
    tables = kp_tables(chart)
    stale = st.session_state.get("astai_draft_signature") != st.session_state.get("astai_chart_request_signature")
    positions_tab, significators_tab, ruling_tab, career_kp_tab = st.tabs(
        ["Positions", "Significators", "Ruling planets", "Career convergence"]
    )
    for tab, render in ((positions_tab, _render_kp_positions), (significators_tab, _render_kp_significators)):
        with tab:
            st.caption(tables.birth_settings())
            st.caption(tables.settings())
            if stale:
                st.info("Recalculate the edited birth details to download their KP tables.")
            render(tables, stale)
    with positions_tab:
        if tables.ephemeris_files:
            with st.expander("Ephemeris files used"):
                st.code("\n".join(tables.ephemeris_files), language=None)
    with ruling_tab:
        consultation = consultation_worksheet(chart, tables.chart_id, stale)
    with career_kp_tab:
        career_worksheet(chart, consultation)


def _render_audit():
    st.write(f"**Birth place used:** {chart.input.place_name}")
    st.write(
        f"**Coordinates used:** {chart.input.latitude:.6f}°, "
        f"{chart.input.longitude:.6f}° · elevation {chart.input.elevation_m:.1f} m"
    )
    for item in chart.audit:
        st.write(f"**{item.status} · {item.code}**: {item.message}")
    st.caption(
        f"UTC: {chart.metadata.utc_datetime} · Julian day UT: {chart.metadata.julian_day_ut:.9f}"
    )
    st.code(chart.metadata.calculation_fingerprint, language=None)
    with st.expander("Raw reusable chart JSON"):
        st.json(chart.model_dump(mode="json"))


with explorer_tab:
    views = enabled_views(chart, snapshot.omissions if snapshot else ())
    if chart.kala_bala is None:
        st.caption("This calculation predates Kala Bala. Recalculate the birth details to add the strength worksheet.")
    with st.expander("Enabled systems for this calculation"):
        st.table([{"View": label, "Available method": method} for _,label,method in views])
    groups = list(dict.fromkeys(group for group,_,_ in views))
    renderers = {"Planetary positions": _render_positions, "Lagna (D1)": _render_d1, "Bhava / Chalit": _render_bhava,
        "Placidus cusps": _render_cusps, "KP positions": _render_kp, "Shodashavarga": _render_varga_panel, "Ashtakavarga": _render_ashtakavarga_panel,
        "Kala Bala": lambda: kala_worksheet(chart), "Panchanga": _render_panchanga, "Vimshottari": _render_dasha, "Audit": _render_audit}
    for group, tab in zip(groups, st.tabs(groups), strict=True):
        with tab:
            labels = [label for family,label,_ in views if family == group]
            panels = st.tabs(labels) if len(labels)>1 else [st.container()]
            for label, panel in zip(labels, panels, strict=True):
                with panel:
                    renderers[label]()

with evidence_tab:
    st.caption("For the consultation-based KP comparison, open Charts and periods → KP system → Career convergence.")
    if snapshot:
        st.caption(f"{snapshot.schema_version} · {snapshot.as_of.isoformat()} · {snapshot.coordinate_source}")
        houses = [
            {"House": key, "Sign": fact.value.sign, "Lord": fact.value.lord,
             "Occupants": ", ".join(fact.value.occupants) or "Empty"}
            for key, fact in snapshot.facts.items() if fact.units == "house"
        ]
        st.table(houses)
        for level in ("MD", "AD", "PD"):
            fact = snapshot.facts.get(f"vimshottari.{level}")
            if fact:
                period = fact.value
                st.write(f"{level}: {period.lord} · {period.start.isoformat()} to {period.end.isoformat()}")
        st.json({key: fact.model_dump(mode="json") for key, fact in snapshot.facts.items()}, expanded=False)
        st.write("Unavailable evidence")
        for key, omission in snapshot.omissions.items():
            st.caption(f"{key} · {omission.reason}")
        download_json("Download evidence snapshot", "chart-snapshot.json", snapshot.model_dump_json())

        st.subheader("Career rule ledger")
        draft_review = st.checkbox("Inspect draft rules", key=widget_key("career_draft_review"))
        experimental = st.checkbox("Include experimental rules (T3)", key=widget_key("career_experimental"))
        packet = build_career_packet(snapshot, draft_review=draft_review, include_experimental=experimental)
        st.caption(f"Snapshot {packet.snapshot_id[:12]} · {packet.as_of.isoformat()} · "
                   f"rule pack {packet.rule_pack_hash[:12]}")
        if draft_review:
            st.info("Domain review preview. Draft findings are pending sign-off.")
        if packet.findings:
            st.write(f"Traditional reading · {packet.theme}")
            st.table([{"Rule": f"{f.rule.id} r{f.rule.revision}", "Finding": f.rule.finding,
                       "Technique": f.rule.family, "Direction": (f"{f.rule.direction} ({f.rule.qualifier})"
                           if f.rule.qualifier else f.rule.direction), "Tier": f.rule.tier,
                       "Facts": ", ".join(f.fact_ids), "Counterevidence": f.rule.counterevidence,
                       "Limit": f.rule.limit} for f in packet.findings])
        elif not draft_review and all(row.review_status == "draft" for row in packet.coverage):
            st.info("No career rules have domain-review approval.")
        else:
            st.info("No eligible career rules matched this snapshot.")
        st.write(f"Verdict: {packet.verdict.direction} · Confidence: {packet.verdict.confidence}")
        if packet.verdict.votes:
            st.table([{"Counted technique": ", ".join(v.families), "Direction": v.direction,
                       "Contributing rules": ", ".join(v.rule_ids)} for v in packet.verdict.votes])
        st.caption(packet.verdict.rationale)
        with st.expander("Rule coverage, sources and omissions"):
            st.json(packet.model_dump(mode="json"), expanded=False)
            if draft_review:
                st.write("Draft catalogue and source variants")
                st.json([rule.model_dump(mode="json") for rule in RULES], expanded=False)


with guide_tab:
    if snapshot:
        career_guide(snapshot, private_directory, private_config)

with life_tab:
    if snapshot:
        life_overview(snapshot, private_directory, private_config)
