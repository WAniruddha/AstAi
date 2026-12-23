"""Inspection of the strength values in the selected natal response."""

import json

import streamlit as st

from astai.evidence import chart_identifier
from astai.kala_notes import COMPARE, EXAMPLE, kala_worksheet_pdf, reading_notes
from astai.models import ChartResponse
from astai.private_ui import download_json, inline_download


TERMS = (
    ("natonnata", "Natonnata", "Let t be hours from the nearest local mean midnight. Sun, Jupiter and Venus receive 5t, "
     "Moon, Mars and Saturn receive 60 − 5t, and Mercury receives 60."),
    ("paksha", "Paksha", "Divide the shorter Sun–Moon arc by 3 for the benefic base. Jupiter, Venus and Mercury receive "
     "that base, the Moon receives twice the base, and Sun, Mars and Saturn receive 60 minus the base."),
    ("tribhaga", "Tribhaga", "Divide sunrise to sunset or sunset to sunrise into three equal intervals. Day rulers are "
     "Mercury, Sun and Saturn. Night rulers are Moon, Venus and Mars. The active ruler and Jupiter each receive 60."),
    ("vara", "Vara", "The weekday lord of the preceding local sunrise receives 45."),
    ("hora", "Hora", "The current 60-minute hour lord receives 60. Count from sunrise starting at the Vara lord, cycling "
     "through Sun, Venus, Mercury, Moon, Saturn, Jupiter and Mars."),
    ("masa", "Masa", "The civil weekday lord at the Sun’s last entry into its current Lahiri sign receives 30. "
     "This is the V3.1 solar-month approximation."),
    ("abda", "Abda", "The civil weekday lord at the most recent Lahiri Aries ingress receives 15. "
     "This is the V3.1 solar-year approximation."),
    ("ayana", "Ayana", "For north-positive declination δ, use 30 × (1 + δ/23.45°). Reverse δ for Moon and Saturn, "
     "use |δ| for Mercury, clip to 0–60, then double the Sun’s result."),
    ("yuddha", "Yuddha", "Check Mars, Mercury, Jupiter, Venus and Saturn in pairs. A shorter longitude separation below "
     "1° triggers the V3.1 zero-with-warning convention. Affected rows retain their pre-war subtotal."),
)


def kala_worksheet(chart: ChartResponse) -> None:
    sheet = chart.kala_bala
    notes = reading_notes(sheet.solar, chart.input.timezone)
    st.subheader("Kala Bala")
    st.caption(f"Temporal strength · virupas (60 = 1 rupa) · {chart.metadata.local_datetime} · {chart.input.timezone} · "
               f"{chart.input.latitude:.6f}°, {chart.input.longitude:.6f}° · {chart.metadata.actual_ephemeris_backend} backend")
    st.write(notes["how_to_read"])
    st.markdown(f"**Hora for this chart**  \n{notes['chart_hora']}")
    for note in sheet.warnings:
        st.warning(note)
    fields = [(key, label) for key, label, _ in TERMS]
    if sheet.war_pairs:
        fields.append(("before_yuddha_virupas", "Before Yuddha"))
        for pair in sheet.war_pairs:
            st.write(f"{' and '.join(pair.planets)} · {pair.separation_degrees:.6f}° apart")
    fields.append(("total_virupas", "Total Kala Bala"))
    records = [{"Kala Bala (virupas)": label, **{r.planet: getattr(r, key) for r in sheet.rows}} for key, label in fields]
    st.dataframe(records, hide_index=True, height=(len(records) + 1) * 35 + 4,
                 column_config={r.planet: st.column_config.NumberColumn(format="%.2f") for r in sheet.rows})

    with st.expander(COMPARE):
        for label, text in notes["comparison_steps"].items():
            st.markdown(f"**{label}**  \n{text}")
    with st.expander(EXAMPLE):
        for label, text in notes["saswad_reference"].items():
            st.markdown(f"**{label}**  \n{text}")
        st.caption(notes["reference_sources"])
    with st.expander("Calculation details and formulas"):
        st.write(f"Method `{sheet.method}` · local mean solar time {sheet.local_mean_hours:.6f} hours · "
                 f"Sun–Moon separation {sheet.sun_moon_separation_degrees:.6f}°.")
        for label, solar in (("Upper limb", sheet.solar), ("Disc centre (sunrise boundary check)", sheet.disc_centre)):
            if solar is None:
                continue
            if solar.sunrise:
                st.write(f"{label} sunrise {solar.sunrise.isoformat()} · Vara lord {solar.vara_lord} · "
                         f"Hora {solar.hora_number}, {solar.hora_lord}.")
            if solar.third:
                st.write(f"{label} · {solar.phase}, third {solar.third}, {solar.third_lord} · "
                         f"{solar.interval_start.isoformat()} to {solar.interval_end.isoformat()}.")
        for label, crossing in (("Masa", sheet.month_ingress), ("Abda", sheet.year_ingress)):
            if crossing:
                st.write(f"{label} · Sun entered {crossing.sign} on {crossing.local_time.isoformat()} · {crossing.weekday_lord}.")
        st.dataframe([{"Planet": r.planet, "Declination (°)": r.declination_degrees} for r in sheet.rows], hide_index=True)
        st.caption("All nine formulas use the Kundali Master Prompt V3.1, §9.1(iii).")
        st.table([{"Term": label, "V3.1 formula": rule} for _, label, rule in TERMS])
    if st.session_state.get("astai_chart_request_signature") != st.session_state.get("astai_draft_signature"):
        st.info("Recalculate the edited birth details to download their Kala Bala worksheet.")
        return
    payload = {"chart_id": chart_identifier(chart), "local_datetime": chart.metadata.local_datetime,
               "utc_datetime": chart.metadata.utc_datetime, "timezone": chart.input.timezone,
               "latitude": chart.input.latitude, "longitude": chart.input.longitude, "elevation_m": chart.input.elevation_m,
               "backend": chart.metadata.actual_ephemeris_backend, "ephemeris_version": chart.metadata.ephemeris_library_version,
               "audit": [a.model_dump() for a in chart.audit if a.code.startswith("KALA_BALA") or a.code == "EPHEMERIS_FILES"],
               "kala_bala": sheet.model_dump(mode="json"), "reading_notes": notes}
    inline_download("Download Kala Bala worksheet with notes (PDF)", "astai-kala-bala.pdf", "application/pdf",
                    kala_worksheet_pdf(payload, records))
    download_json("Download Kala Bala worksheet (JSON)", "astai-kala-bala.json", json.dumps(payload, ensure_ascii=False))
