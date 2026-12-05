from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from threading import Barrier

import pytest

from astai.engine import calculate_chart
from astai.evidence import ProductBirthData, project_snapshot
from astai.private_store import JobSpec, LeaseError, PrivateStore, ReportBody, new_owner_key
from astai.storage_config import StorageConfig, storage_config
from synthetic.chart_inputs import chart_requests


@pytest.fixture(scope="module")
def snapshot():
    request = next(chart_requests())
    birth = ProductBirthData(**request["birth"])
    return project_snapshot(calculate_chart(birth), datetime.fromisoformat(request["as_of"]))


def test_owner_can_reopen_and_erase_only_their_saved_revision(tmp_path, snapshot):
    owner, stranger = new_owner_key(), new_owner_key()
    store = PrivateStore(tmp_path)
    run = store.save(owner, snapshot)
    reopened = PrivateStore(tmp_path)
    assert reopened.load(owner, run).model_dump_json() == snapshot.model_dump_json()
    assert reopened.list_runs(stranger) == []
    with pytest.raises(LookupError):
        reopened.load(stranger, run)
    reopened.delete(stranger, run)
    assert reopened.list_runs(owner)[0].id == run
    reopened.delete(owner, run)
    reopened.delete(owner, run)
    assert reopened.list_runs(owner) == []


def test_first_migration_and_unsupported_version(tmp_path):
    import sqlite3
    store = PrivateStore(tmp_path)
    assert store.db.stat().st_mode & 0o077 == 0
    assert store.ledger.stat().st_mode & 0o077 == 0
    with sqlite3.connect(store.db) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 1
        conn.execute("PRAGMA user_version=77")
    with pytest.raises(RuntimeError, match="Unsupported"):
        PrivateStore(tmp_path)


def test_failed_save_is_atomic(tmp_path, snapshot):
    import sqlite3
    store = PrivateStore(tmp_path)
    owner = new_owner_key()
    with sqlite3.connect(store.db) as conn:
        conn.execute("""CREATE TRIGGER simulate_failure BEFORE INSERT ON charts
                        BEGIN SELECT RAISE(ABORT,'test interruption'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        store.save(owner, snapshot)
    assert store.list_runs(owner) == []
    with sqlite3.connect(store.db) as conn:
        assert conn.execute("SELECT COUNT(*) FROM inputs").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM profiles").fetchone()[0] == 0


SPEC = JobSpec(kind="example", rule_version="rules-1", model_version="offline-1", template_version="layout-1")
BODY = ReportBody(sections={"summary": "Fictional result"})


def test_jobs_recover_with_fencing_and_idempotent_completion(tmp_path, snapshot):
    now = [10_000.]
    def clock():
        return now[0]
    store = PrivateStore(tmp_path, clock=clock)
    owner, other = new_owner_key(), new_owner_key()
    run = store.save(owner, snapshot)
    job = store.create_job(owner, run, SPEC)
    first = store.claim(owner, job)
    assert first.run == run and first.spec == SPEC
    now[0] = first.deadline
    after_restart = PrivateStore(tmp_path, clock=clock)
    assert after_restart.pending_jobs(other) == []
    assert after_restart.pending_jobs(owner) == [job]
    second = after_restart.claim(owner, job)
    assert second.token != first.token
    with pytest.raises(LeaseError):
        store.complete(owner, first, BODY)
    with pytest.raises(LookupError):
        store.complete(other, second, BODY)
    report = store.complete(owner, second, BODY)
    assert store.complete(owner, second, BODY) == report
    with pytest.raises(LeaseError):
        store.complete(owner, second, ReportBody(sections={}))
    assert store.create_job(owner, run, SPEC) == job
    assert store.claim(owner, job) is None
    assert store.list_reports(owner, run) == [report]
    with pytest.raises(LookupError):
        store.export_report(other, report)
    assert json.loads(store.export_report(owner, report))["versions"] == SPEC.model_dump()
    for action in (store.claim, store.expire_job):
        with pytest.raises(LookupError):
            action(other, job)
    store.delete(owner, run)
    with pytest.raises(LookupError):
        store.export_report(owner, report)
    with pytest.raises(LookupError):
        store.complete(owner, second, BODY)


def test_duplicate_submit_and_claim_are_serialized(tmp_path, snapshot):
    store = PrivateStore(tmp_path)
    owner = new_owner_key()
    barrier = Barrier(4)
    def worker(_):
        barrier.wait()
        run = store.save(owner, snapshot)
        job = store.create_job(owner, run, SPEC)
        return run, job, store.claim(owner, job)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(worker, range(4)))
    assert len({(run, job) for run, job, _ in results}) == 1
    assert sum(claim is not None for _, _, claim in results) == 1


def test_all_generation_versions_are_part_of_request_identity(tmp_path, snapshot):
    store = PrivateStore(tmp_path)
    owner = new_owner_key()
    run = store.save(owner, snapshot)
    jobs = {store.create_job(owner, run, SPEC)}
    for field in ("rule_version", "model_version", "template_version", "kind"):
        jobs.add(store.create_job(owner, run, SPEC.model_copy(update={field: "v2"})))
    assert len(jobs) == 5
    later = project_snapshot(snapshot.chart, datetime(2027, 1, 1, tzinfo=timezone.utc))
    later_job = store.create_job(owner, store.save(owner, later), SPEC)
    assert later_job not in jobs
    changed = snapshot.model_copy(update={"engine_version": "new"})
    with pytest.raises(ValueError, match="identity conflict"):
        store.save(owner, changed)
    changed_birth = snapshot.chart.input.model_copy(update={"name": "Another fictional alias"})
    changed_snapshot = project_snapshot(calculate_chart(changed_birth), snapshot.as_of)
    new_run = store.save(owner, changed_snapshot)
    assert store.create_job(owner, new_run, SPEC) not in jobs


def test_bounded_attempts_job_deadline_and_explicit_expiry(tmp_path, snapshot):
    now = [100.]
    cfg = StorageConfig(lease_seconds=10, job_lifetime_minutes=1, max_attempts=2)
    store = PrivateStore(tmp_path, cfg, clock=lambda: now[0])
    owner = new_owner_key()
    run = store.save(owner, snapshot)
    job = store.create_job(owner, run, SPEC)
    for _ in range(2):
        claim = store.claim(owner, job)
        now[0] = claim.deadline
    assert store.claim(owner, job) is None
    waiting = store.create_job(owner, run, SPEC.model_copy(update={"kind": "waiting"}))
    now[0] += 60
    assert store.claim(owner, waiting) is None
    job = store.create_job(owner, run, SPEC.model_copy(update={"kind": "cancelled"}))
    claim = store.claim(owner, job)
    store.expire_job(owner, job)
    with pytest.raises(LeaseError):
        store.complete(owner, claim, BODY)


def test_deleted_run_cannot_be_restored_or_completed_by_late_writer(tmp_path, snapshot):
    from shutil import copyfile
    directory = tmp_path / "private"
    backup = tmp_path / "backup.sqlite3"
    owner = new_owner_key()
    store = PrivateStore(directory)
    run = store.save(owner, snapshot)
    job = store.create_job(owner, run, SPEC)
    claim = store.claim(owner, job)
    copyfile(store.db, backup)  # Closed, quiescent database, registry kept separately.
    store.delete(owner, run)
    copyfile(backup, store.db)
    restored = PrivateStore(directory)
    assert restored.list_runs(owner) == []
    with pytest.raises(LookupError):
        restored.complete(owner, claim, BODY)
    assert restored.save(owner, snapshot) != run
    store.ledger.unlink()
    with pytest.raises(RuntimeError, match="incomplete"):
        PrivateStore(directory)


def test_saved_deadline_renewal_and_expiry_on_restart(tmp_path, snapshot):
    now = [100.]
    store = PrivateStore(tmp_path, clock=lambda: now[0])
    owner = new_owner_key()
    run = store.save(owner, snapshot)
    initial = store.list_runs(owner)[0].expires
    assert initial == now[0] + 30 * 86400
    now[0] += 3600
    assert store.save(owner, snapshot) == run
    assert store.list_runs(owner)[0].expires == initial
    store.renew(owner, run)
    now[0] = initial
    assert store.load(owner, run).snapshot_id == snapshot.snapshot_id
    now[0] += 3600
    assert PrivateStore(tmp_path, clock=lambda: now[0]).list_runs(owner) == []


def test_offline_restore_replays_erasure_and_expiry_before_reopening_survivor(tmp_path, snapshot, monkeypatch):
    from contextlib import closing
    from shutil import copy2
    import sqlite3
    import subprocess
    import sys
    import time

    day = 86400
    today = time.time()
    clock = [today - 31 * day]
    source = PrivateStore(tmp_path / "source", clock=lambda: clock[0])
    expired, erased, kept = [new_owner_key() for _ in range(3)]

    def save_report(owner):
        run = source.save(owner, snapshot)
        job = source.create_job(owner, run, SPEC)
        report = source.complete(owner, source.claim(owner, job), BODY)
        return run, report

    expired_run, expired_report = save_report(expired)
    clock[0] = today - 2 * day
    erased_run, erased_report = save_report(erased)
    kept_run, kept_report = save_report(kept)
    expected = source.export_report(kept, kept_report)

    # Take the quiescent content backup with all three reports still accessible.
    assert source.export_report(expired, expired_report)
    assert source.export_report(erased, erased_report)
    restored_dir = tmp_path / "staged"
    restored_dir.mkdir(mode=0o700)
    copy2(source.db, restored_dir / source.db.name)
    source.delete(erased, erased_run)
    copy2(source.ledger, restored_dir / source.ledger.name)

    monkeypatch.setenv("ASTAI_STORE_DIR", str(restored_dir))
    subprocess.run([sys.executable, "-m", "astai.private_store"], check=True)
    # Inspect the operator's cleaned database before another store open can run cleanup.
    backup_uri = (restored_dir / source.db.name).as_uri() + "?mode=ro"
    with closing(sqlite3.connect(backup_uri, uri=True)) as db:
        assert db.execute("SELECT id FROM runs").fetchall() == [(kept_run,)]
        assert db.execute("SELECT id FROM reports").fetchall() == [(kept_report,)]
    restored = PrivateStore(restored_dir, clock=lambda: clock[0])
    for owner, run, report in ((expired, expired_run, expired_report), (erased, erased_run, erased_report)):
        assert restored.list_runs(owner) == []
        with pytest.raises(LookupError):
            restored.load(owner, run)
        with pytest.raises(LookupError):
            restored.export_report(owner, report)
    assert [r.id for r in restored.list_runs(kept)] == [kept_run]
    assert restored.load(kept, kept_run).model_dump_json() == snapshot.model_dump_json()
    assert restored.export_report(kept, kept_report) == expected


def test_config_override_and_unknown_or_inconsistent_settings(tmp_path, monkeypatch):
    from pydantic import ValidationError
    path = tmp_path / "local.toml"
    monkeypatch.setenv("ASTAI_CONFIG", str(path))
    path.write_text("[storage]\nsaved_days = 2\n")
    assert storage_config().saved_days == 2
    for value in ("unknown = 1", "saved_days = 0", "job_lifetime_minutes = 1"):
        path.write_text(f"[storage]\n{value}\n")
        with pytest.raises(ValidationError):
            storage_config()


def test_restore_rejects_an_unrelated_ledger(tmp_path):
    from shutil import copyfile
    first = PrivateStore(tmp_path / "first")
    second = PrivateStore(tmp_path / "second")
    copyfile(second.ledger, first.ledger)
    with pytest.raises(RuntimeError, match="different store"):
        PrivateStore(first.db.parent)


def test_snapshot_and_report_metadata_exclude_private_identity(tmp_path, snapshot):
    import sqlite3

    owner = new_owner_key()
    store = PrivateStore(tmp_path)
    run = store.save(owner, snapshot)
    job = store.create_job(owner, run, SPEC)
    store.complete(owner, store.claim(owner, job), BODY)
    with sqlite3.connect(store.db) as db:
        for table in ("profiles", "runs", "charts", "jobs", "reports"):
            for row in db.execute(f"SELECT * FROM {table}"):
                assert snapshot.chart.input.name not in str(row)
                assert owner not in str(row)
        assert "input" not in json.loads(db.execute("SELECT payload FROM charts").fetchone()[0])["chart"]
