"""Career guide scoped to the currently displayed calculation and private session."""
import base64
import sqlite3
from uuid import NAMESPACE_URL, uuid5

import streamlit as st

from astai.career_guide import KIND, JobPending, generate, read_saved, saved_guide
from astai.chart_explorer import report_charts
from astai.chart_ui import show_report_charts
from astai.guide_pdf import report_pdf
from astai.guide_provider import Provider
from astai.guide_writer import TITLES, displayed_facts, period_convention, reading_label
from astai.kp import ARCHIVED_KP_NOTE
from astai.private_store import ExpiredJob
from astai.private_ui import _local_store, widget_key


def _render(report, saved_at, charts):
    st.caption(f"Revision {report.revision_id} · generated {report.created_at.isoformat()} · "
               f"{report.mode} · {report.backend} · calculation {report.chart_id[:12]} · snapshot {report.snapshot_id[:12]}")
    st.write(reading_label(report))
    if report.kp is None:
        st.caption(ARCHIVED_KP_NOTE)
    if charts.source_note:
        st.caption(charts.source_note)
    show_report_charts(charts.diagrams, ("D1", "D9"))
    if report.mode == "offline fallback":
        st.info("The deterministic writer completed this guide after the provider was unavailable or its draft failed validation.")
    facts = {row.key: row for row in report.evidence}
    for section in report.draft.sections:
        st.subheader(TITLES[section.id])
        st.write(section.interpretation)
        if section.id == "synthesis":
            show_report_charts(charts.diagrams, ("D10",))
            if report.chart_trace:
                st.write(report.chart_trace)
        for fact in displayed_facts(section, facts, report.chart_trace):
            st.write(f"{fact.key} · {fact.value}")
        st.caption(section.limitation)
        if section.experiment:
            if section.id == "synthesis":
                st.markdown("**Practical next step**")
            st.write(section.experiment)
        refs = section.finding_ids + section.fact_ids
        if refs:
            st.markdown(" · ".join(f"[{k}](#guide-{k.replace('.', '-').lower()})" for k in refs))
    st.subheader("Technical annex")
    st.caption(report.rationale)
    st.caption(f"Chart saved {saved_at.isoformat()}" if saved_at else "Session chart at generation")
    st.caption(period_convention(report))
    st.caption(f"{report.method_profile} · {report.precision}")
    for rule in report.rules:
        st.subheader(rule.key, anchor="guide-" + rule.key.replace(".", "-").lower())
        st.write(rule.meaning, rule.limit, rule.counterevidence)
        st.caption(f"Revision {rule.revision} · {rule.school} · {rule.tier} · {rule.family} · {rule.direction}")
        st.caption(f"{rule.predicate} · {rule.variant}")
        st.caption(f"{rule.source} · {rule.locator} · {rule.review_record}")
    for fact in report.evidence:
        st.subheader(fact.key, anchor="guide-" + fact.key.replace(".", "-").lower())
        st.write(fact.value)
        st.caption(f"{fact.framework} · {fact.method} · {fact.audit_code} · {', '.join(fact.sources)}")
    with st.expander("Rule coverage and omissions"):
        for item in (*report.coverage, *report.omissions):
            st.write(item)
    if st.checkbox("Prepare PDF downloads", key=widget_key("pdf_" + report.revision_id)):
        for annex, label in ((False, "Career guide with annex"), (True, "Technical annex")):
            encoded = base64.b64encode(report_pdf(report, annex_only=annex, saved_at=saved_at, charts=charts)).decode("ascii")
            filename = ("annex-" if annex else "career-") + report.revision_id + ".pdf"
            st.markdown(f'<a download="{filename}" href="data:application/pdf;base64,{encoded}">Download {label}</a>',
                        unsafe_allow_html=True)


def career_guide(snapshot, directory, config):
    state = st.session_state
    st.header("Career guide")
    st.caption(f"Analysis instant {snapshot.as_of.isoformat()}.")
    if state.get("astai_draft_signature") != state.get("astai_chart_request_signature"):
        st.info("Recalculate the edited birth details to generate or open their guide.")
        return
    provider = Provider.configured()
    owner, run = state.get("private_owner"), state.get("private_open_run")
    saved = state.get("private_snapshot")
    store = _local_store(str(directory), config) if owner and run and saved and saved.snapshot_id == snapshot.snapshot_id else None
    history = {r.revision_id: r for r in state.get("session_guides", ()) if r.snapshot_id == snapshot.snapshot_id}
    try:
        reports = store.list_reports(owner, run, KIND) if store else []
        if reports:
            selected = st.selectbox("Saved career guide revision", reports[::-1], key=widget_key("guide_history_"+run+state.get("guide_history_generation", "")))
            report = read_saved(store, owner, run, selected)
        else:
            report = None
            if history:
                selected = st.selectbox("Session career guide revision", list(history)[::-1],
                                        key=widget_key("history_" + next(reversed(history))))
                report = history[selected]
        if not store:
            st.caption("Session only. Save this chart on this device to keep its guides and revision history.")
        latest = reports[-1] if reports else next(reversed(history), "")
        action_key = f"{snapshot.snapshot_id}/{run}/{latest}"
        retry_key = "guide_retry_" + action_key
        retry = state.get(retry_key)
        consent = False
        if provider.available:
            consent = st.checkbox(
                f"Send approved evidence references and writing options to Z.ai ({provider.model}) for this generation",
                key=widget_key(f"provider_{action_key}/{retry}"))
        else:
            st.caption("Deterministic offline writer")
        label = "Generate another career guide revision" if report else "Generate career guide"
        if retry:
            label = "Start a new guide after the expired request"
        if st.button(label, key=widget_key(f"gen_{action_key}/{retry}")):
            if store:
                generation = uuid5(NAMESPACE_URL, f"{run}/{latest}/{consent}") if reports else None
                if retry:
                    generation = uuid5(NAMESPACE_URL, f"{generation}/{retry}/{consent}")
                try:
                    report = saved_guide(store, owner, run, opt_in=consent, provider=provider, generation_id=generation)
                except ExpiredJob:
                    state[retry_key] = (retry or 0) + 1
                    st.rerun()
                state.pop(retry_key, None)
                # Rotate the history picker so its default becomes the newest revision.
                state["guide_history_generation"] = report.revision_id
                st.rerun()
            else:
                new = generate(snapshot, opt_in=consent, provider=provider)
                state["session_guides"] = [*state.get("session_guides", ()), new]
                st.rerun()
        if report:
            _render(report, store.saved_at(owner, run) if store else None, report_charts(report, snapshot))
    except JobPending as exc:
        st.info(str(exc))
    except (LookupError, ValueError, OSError, sqlite3.Error, RuntimeError):
        st.error("The guide could not be opened or generated. The calculated chart is still available.")
