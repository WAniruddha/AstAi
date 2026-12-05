"""Session lifecycle and opt-in saved library for the local Streamlit pilot."""
from __future__ import annotations

import base64
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from threading import Thread
import time
from uuid import uuid4

import streamlit as st

from astai.evidence import ChartSnapshot, project_snapshot
from astai.private_store import PrivateStore, new_owner_key
from astai.product_inputs import calculation_request_signature
from astai.storage_config import StorageConfig


@st.cache_resource(show_spinner=False)
def _local_store(directory: str, config: StorageConfig) -> PrivateStore:
    # This resource holds paths and policy only. Each operation opens its own transaction.
    store = PrivateStore(Path(directory), config)

    def maintain() -> None:
        while True:
            time.sleep(config.cleanup_seconds)
            try:
                store.cleanup()
            except sqlite3.OperationalError:
                # A temporarily unavailable disk is retried. Reads also check deadlines.
                continue

    Thread(target=maintain, daemon=True, name="astai-retention").start()
    return store


def widget_key(name: str) -> str:
    epoch = st.session_state.get("private_epoch")
    return f"{epoch}-{name}" if epoch else name


def _clear() -> None:
    # Rotate widget identities too: the browser can replay old values across a rerun.
    st.session_state.clear()
    st.session_state["private_epoch"] = uuid4().hex


def _reset(owner: str | None = None) -> None:
    _clear()
    if owner:
        st.session_state["private_owner"] = owner
    st.rerun()


def session_guard(directory: Path, config: StorageConfig) -> None:
    def check() -> None:
        last = st.session_state.get("private_last_activity", time.monotonic())
        if time.monotonic() - last >= config.session_idle_minutes * 60:
            _reset()
        owner = st.session_state.get("private_owner")
        opened = st.session_state.get("private_open_run")
        if owner and opened:
            store = _local_store(str(directory), config)
            if all(row.id != opened for row in store.list_runs(owner)):
                _reset(owner)

    # Full app runs represent interaction. Timer-only fragment runs never extend idle life.
    st.fragment(run_every=config.cleanup_seconds)(check)()
    st.session_state["private_last_activity"] = time.monotonic()
    if (directory / "runs.sqlite3").exists():
        _local_store(str(directory), config)


def current_snapshot() -> ChartSnapshot:
    state = st.session_state
    instant = datetime.fromisoformat(state[widget_key("astai_analysis_time")])
    loaded = state.get("private_snapshot")
    if loaded is not None and loaded.as_of == instant:
        return loaded
    return project_snapshot(state["astai_chart"], instant, state.get("astai_coordinate_source", "caller_supplied"))


def inline_download(label: str, filename: str, content_type: str, payload: bytes) -> None:
    # Inline, session-delivered bytes avoid an unscoped server download URL.
    encoded = base64.b64encode(payload).decode("ascii")
    st.markdown(f'<a download="{filename}" href="data:{content_type};base64,{encoded}">{label}</a>',
                unsafe_allow_html=True)


def download_json(label: str, filename: str, payload: str) -> None:
    inline_download(label, filename, "application/json", payload.encode())


def _load_saved(store: PrivateStore, owner: str, run: str) -> None:
    saved = store.load(owner, run)
    # Clear the previous chart and draft widgets before displaying the owned revision.
    _clear()
    st.session_state[widget_key("astai_analysis_time")] = saved.as_of.isoformat()
    # Restore the picker too. Opening an older revision must keep export and delete on it.
    st.session_state[widget_key("saved_revision")] = run
    st.session_state["opened_birth"] = saved.chart.input
    st.session_state["opened_coordinate_source"] = saved.coordinate_source
    st.session_state["astai_chart_request_signature"] = (
        calculation_request_signature(saved.chart.input), saved.coordinate_source
    )
    st.session_state.update(private_owner=owner, private_open_run=run, private_snapshot=saved,
                            astai_chart=saved.chart, astai_coordinate_source=saved.coordinate_source)
    st.rerun()


def library(directory: Path, config: StorageConfig) -> None:
    try:
        _library_controls(directory, config)
    except LookupError:
        st.warning("This saved revision has expired or was deleted.")
    except (OSError, sqlite3.Error, RuntimeError, ValueError):
        # No raw database, validation or input text enters Streamlit's exception logs.
        st.error("The private library could not complete the operation. Check device storage and permissions.")


def _library_controls(directory: Path, config: StorageConfig) -> None:
    state = st.session_state
    owner = state.get("private_owner")
    st.subheader("Private library")
    if state.get("astai_chart") is not None:
        st.caption(f"Save the confirmed chart and analysis instant on this device for {config.saved_days} days.")
        if st.button("Save on this device"):
            try:
                snapshot = current_snapshot()
            except ValueError:
                st.error("Enter a valid analysis instant with a UTC offset before saving.")
                return
            store = _local_store(str(directory), config)
            owner = owner or new_owner_key()
            run = store.save(owner, snapshot)
            state.update(private_owner=owner, private_open_run=run, private_snapshot=snapshot)
            from astai.career_guide import saved_guide
            from astai.life_report import saved_life
            for state_key, persist in (("session_guides", saved_guide), ("session_life", saved_life)):
                for report in state.get(state_key, ()):
                    if report.snapshot_id == snapshot.snapshot_id and report.revision_id not in store.list_reports(owner, run):
                        persist(store, owner, run, session_revision=report)
                state[state_key] = [r for r in state.get(state_key, ()) if r.snapshot_id != snapshot.snapshot_id]
            state[widget_key("saved_revision")] = run
            st.rerun()

    if not owner:
        if st.checkbox("Reopen a saved library", key=widget_key("reopen_library")):
            code = st.text_input("Recovery key", type="password", key=widget_key("unlock_key"))
            if st.button("Unlock saved charts"):
                if (directory / "runs.sqlite3").exists() and _local_store(str(directory), config).list_runs(code):
                    _reset(code)
                st.error("No saved charts are available for that key.")
        return

    store = _local_store(str(directory), config)
    st.caption("Keep your recovery key to reopen this library after closing the session.")
    if st.checkbox("Show recovery key", key=widget_key("show_key")):
        st.code(owner, language=None)
    if st.button("Lock library and clear session"):
        _reset()
    runs = store.list_runs(owner)
    if not runs:
        st.caption("No saved charts.")
        return
    by_id = {row.id: row for row in runs}

    def revision_label(run_id: str) -> str:
        row = by_id[run_id]
        saved_at = datetime.fromtimestamp(row.created, timezone.utc)
        return (f"{row.name or 'Unnamed chart'} · {row.birth_date} {row.birth_time} · "
                f"saved {saved_at:%Y-%m-%d %H:%M:%S UTC} · {row.id[:12]}")

    run = st.selectbox("Saved revision", list(by_id), format_func=revision_label,
                       key=widget_key("saved_revision"))
    expires = datetime.fromtimestamp(by_id[run].expires, timezone.utc)
    st.caption(f"Selected revision expires {expires:%Y-%m-%d %H:%M UTC}.")
    # A stale click from another tab or an expiry must never act on the next row.
    if st.button("Open saved chart", key=widget_key(f"open_{run}")):
        _load_saved(store, owner, run)
    if st.button("Renew saved chart", key=widget_key(f"renew_{run}")):
        store.renew(owner, run)
        st.rerun()
    if st.button("Delete saved chart and reports", key=widget_key(f"delete_{run}")):
        store.delete(owner, run)
        _reset(owner if store.list_runs(owner) else None)
    if st.checkbox("Export saved revision", key=widget_key(f"export_{run}")):
        download_json("Download saved chart JSON", "saved-chart.json", store.load(owner, run).model_dump_json())
        for report in store.list_reports(owner, run):
            download_json(f"Download report {report[:12]}", "saved-report.json", store.export_report(owner, report))
