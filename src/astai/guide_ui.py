"""Career guide scoped to the currently displayed calculation and private session."""
import base64
import sqlite3
from uuid import NAMESPACE_URL, uuid5

import streamlit as st

from astai.career_guide import KIND, JobPending, generate, read_saved, saved_guide
from astai.guide_pdf import report_pdf
from astai.guide_provider import Provider
from astai.guide_writer import TITLES, displayed_facts
from astai.private_ui import _local_store, widget_key


def _render(report):
    st.caption(f"Revision {report.revision_id} · generated {report.created_at.isoformat()} · "
               f"{report.mode} · {report.backend} · snapshot {report.snapshot_id[:12]}")
    st.write(f"Traditional reading · {report.direction} direction · {report.confidence} confidence")
    st.caption(report.rationale)
    if report.mode == "offline fallback":
        st.info("The deterministic writer completed this guide after the provider was unavailable or its draft failed validation.")
    facts = {row.key: row for row in report.evidence}
    for section in report.draft.sections:
        st.subheader(TITLES[section.id])
        st.write(section.interpretation)
        for fact in displayed_facts(section, facts):
            st.write(f"{fact.key} · {fact.value}")
        st.caption(section.limitation)
        if section.experiment:
            st.write(section.experiment)
        refs = section.finding_ids + section.fact_ids
        if refs:
            st.markdown(" · ".join(f"[{k}](#guide-{k.replace('.', '-').lower()})" for k in refs))
    st.subheader("Technical annex")
    st.caption("Chart saved " + (report.chart_saved_at.isoformat() if report.chart_saved_at else "in session at generation (no save date)"))
    st.caption(f"{report.method_profile} · {report.precision}")
    for rule in report.rules:
        st.subheader(rule.key, anchor="guide-" + rule.key.replace(".", "-").lower())
        st.write(rule.meaning, rule.limit, rule.counterevidence)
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
            encoded = base64.b64encode(report_pdf(report, annex_only=annex)).decode("ascii")
            filename = ("annex-" if annex else "career-") + report.revision_id + ".pdf"
            st.markdown(f'<a download="{filename}" href="data:application/pdf;base64,{encoded}">Download {label}</a>',
                        unsafe_allow_html=True)


def career_guide(snapshot, directory, config):
    state = st.session_state
    st.header("Career guide")
    st.caption(f"Analysis instant {snapshot.as_of.isoformat()} · change it in Career evidence.")
    if state.get("astai_draft_signature") != state.get("astai_chart_request_signature"):
        st.info("Recalculate the edited birth details to generate or open their guide.")
        return
    provider = Provider.configured()
    consent = False
    if provider.available:
        consent = st.checkbox(f"Send approved evidence references and writing options to Z.ai ({provider.model}) for this generation",
                              key=widget_key("provider_" + snapshot.snapshot_id))
    else:
        st.caption("Deterministic offline writer")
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
        if st.button("Generate another career guide revision" if report else "Generate career guide",
                     key=widget_key("gen_"+snapshot.snapshot_id+(reports[-1] if reports else next(reversed(history), "")))):
            if store:
                report = saved_guide(store, owner, run, opt_in=consent, provider=provider,
                                     generation_id=uuid5(NAMESPACE_URL, f"{run}/{reports[-1]}/{consent}") if reports else None)
                # Rotate the history picker so its default becomes the newest revision.
                state["guide_history_generation"] = report.revision_id
                st.rerun()
            else:
                new = generate(snapshot, opt_in=consent, provider=provider)
                state["session_guides"] = [*state.get("session_guides", ()), new]
                st.rerun()
        if report:
            _render(report)
    except JobPending as exc:
        st.info(str(exc))
    except (LookupError, ValueError, OSError, sqlite3.Error, RuntimeError):
        st.error("The guide could not be opened or generated. The calculated chart is still available.")
