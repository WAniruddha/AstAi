"""Reader and chart exploration controls for the selected private calculation."""

import base64
import sqlite3
from uuid import NAMESPACE_URL, uuid5

import streamlit as st

from astai.career_guide import JobPending
from astai.chart_explorer import period_rows, report_charts
from astai.chart_ui import chart_image, show_report_charts
from astai.chart_layout import house_rows
from astai.kp import ARCHIVED_KP_NOTE
from astai.life_pdf import life_pdf, period_label, timing_note
from astai.life_report import KIND, generate_life, read_saved_life, saved_life
from astai.private_store import ExpiredJob
from astai.private_ui import _local_store, widget_key


def period_drilldown(chart, chart_key, instant):
    lord_names = {"MD": "major period", "AD": "subperiod", "PD": "sub-subperiod"}
    horizon = chart.vimshottari.coverage_end
    if instant and (not horizon or instant >= horizon):
        st.info(
            "The analysis instant is outside published coverage. Select a calculated interval to explore."
        )
        instant = None
    parent = None
    for level, name in lord_names.items():
        options = period_rows(chart, level, parent)
        if not options:
            st.info(f"No audited {name} rows are available for this selection.")
            return
        active = next((i for i, p in enumerate(options) if instant is not None and p.contains(instant)), None)
        gap = instant is not None and (parent is None or parent.contains(instant)) and active is None
        if gap:
            st.info(
                f"No audited {name} covers the pinned instant in this selection. Choose a different interval to browse."
            )
        index = active if active is not None else (None if gap else 0)
        parent_id = parent.source if parent else "root"
        choice = st.selectbox(
            f"Select {name} ({level})",
            range(len(options)),
            index=index,
            format_func=lambda i, rows=options: period_label(rows[i]),
            key=widget_key(f"drill/{chart_key}/{parent_id}/{level}"),
        )
        if choice is None:
            return
        parent = options[choice]
    st.write(period_label(parent))
    st.caption(
        f"{parent.source} · {chart.vimshottari.methodology} · {chart.vimshottari.year_days:g} days per year · exclusive end"
    )


def render_life(report, saved_at=None, *, snapshot=None):
    charts = report_charts(report, snapshot)
    st.caption(f"Calculation {report.chart_id} · report {report.revision_id}")
    st.caption(
        f"Snapshot {report.snapshot_id[:12]} · analysis {report.as_of.isoformat()} · "
        f"written {report.created_at.isoformat()} · {report.mode} · {report.backend}"
    )
    st.caption(f"Chart saved {saved_at.isoformat()}" if saved_at else "Session chart")
    if report.kp is None:
        st.caption(ARCHIVED_KP_NOTE)
    if charts.source_note:
        st.caption(charts.source_note)
    show_report_charts(charts.diagrams, ("D1", "D9"))
    evidence = {f.key: f for f in report.evidence}
    findings = {f.key: f for f in report.findings}
    for ch in report.draft.sections:
        panel = st.container() if ch.id == "overview" else st.expander(ch.title)
        with panel:
            if ch.id == "overview":
                st.subheader(ch.title)
            st.write(ch.introduction)
            if ch.id == "work":
                career_chart = next((d for d in charts.diagrams if d.code == "D10"), None)
                if career_chart:
                    chart_image(career_chart)
                    st.table(house_rows(career_chart))
                else:
                    st.caption("D10 · Complete house placements are unavailable in this revision.")
            for k in ch.fact_ids:
                st.write(f"{k} · {evidence[k].value}")
            for k in ch.finding_ids:
                f = findings[k]
                st.write(f.meaning)
                st.caption(f"{f.limit} · {f.key} · {f.fact_id} · {f.review_record}")
            if ch.omission:
                st.caption(ch.omission)
            st.markdown("**Practical next step**" if ch.id == "work" else "**Reflection**")
            st.write(ch.reflection)
    st.subheader("Life-course calendar")
    st.caption(timing_note(report))
    for reason in report.period_omissions:
        st.caption(reason)
    st.table(
        [
            {
                "Checkpoint": c.title,
                "Instant": c.instant.isoformat(),
                "Major period": period_label(c.period)
                if c.period
                else "No published major period covers this instant",
                "Reflection": c.reflection,
            }
            for c in report.checkpoints
        ]
    )
    with st.expander("Life overview evidence and methods"):
        st.write(report.method_profile, report.precision)
        st.table(
            [
                {
                    "Fact": f.key,
                    "Value": f.value,
                    "Method": f.method,
                    "Framework": f.framework,
                    "Audit": f.audit_code,
                    "Chart sources": ", ".join(f.sources),
                }
                for f in report.evidence
            ]
        )
        for reason in report.omissions:
            st.write(reason)
    if st.checkbox("Prepare life overview PDFs", key=widget_key("life_pdf_" + report.revision_id)):
        for annex, label in ((False, "Life overview with annex"), (True, "Life technical annex")):
            raw = base64.b64encode(life_pdf(report, annex_only=annex, saved_at=saved_at, charts=charts)).decode("ascii")
            name = ("life-annex-" if annex else "life-overview-") + report.revision_id + ".pdf"
            st.markdown(
                f'<a download="{name}" href="data:application/pdf;base64,{raw}">{label} (PDF)</a>',
                unsafe_allow_html=True,
            )


def life_overview(snapshot, directory, config):
    st.header("Life overview")
    state = st.session_state
    if state.get("astai_draft_signature") != state.get("astai_chart_request_signature"):
        st.info("Recalculate the edited birth details to open their life overview.")
        return
    st.caption(
        f"Calculation {snapshot.chart_id[:12]} · analysis {snapshot.as_of.isoformat()} · offline writer"
    )
    owner, run = state.get("private_owner"), state.get("private_open_run")
    saved = state.get("private_snapshot")
    store = (
        _local_store(str(directory), config)
        if owner and run and saved and saved.snapshot_id == snapshot.snapshot_id
        else None
    )
    history = {
        r.revision_id: r for r in state.get("session_life", ()) if r.snapshot_id == snapshot.snapshot_id
    }
    try:
        ids = store.list_reports(owner, run, KIND) if store else list(history)
        latest = ids[-1] if ids else ""
        revision = None
        if ids:
            pick = st.selectbox(
                "Life overview revision",
                ids[::-1],
                key=widget_key(f"life_history/{snapshot.snapshot_id}/{latest}"),
            )
            revision = read_saved_life(store, owner, run, pick) if store else history[pick]
        retry_key = f"life_retry/{run}/{snapshot.snapshot_id}/{latest}"
        retry = state.get(retry_key, 0)
        label = "Generate another life overview" if ids else "Generate life overview"
        if retry:
            label = "Start a new life overview after expiry"
        if st.button(label, key=widget_key(f"{retry_key}/{retry}")):
            if store:
                generation = uuid5(NAMESPACE_URL, f"{run}/life/{latest}/{retry}") if ids or retry else None
                try:
                    saved_life(store, owner, run, generation_id=generation)
                except ExpiredJob:
                    state[retry_key] = retry + 1
                    st.rerun()
            else:
                state["session_life"] = [*state.get("session_life", ()), generate_life(snapshot)]
            state.pop(retry_key, None)
            st.rerun()
        if revision:
            render_life(revision, store.saved_at(owner, run) if store else None, snapshot=snapshot)
    except JobPending as exc:
        st.info(str(exc))
    except (LookupError, ValueError, OSError, sqlite3.Error, RuntimeError):
        st.error("The life overview could not be opened. The calculated chart remains available.")
