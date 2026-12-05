"""Owner-scoped SQLite repository for F1 snapshots and leased report work."""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import sqlite3
import time
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, JsonValue

from astai.evidence import ChartSnapshot, Nonblank
from astai.storage_config import StorageConfig


def new_owner_key() -> str:
    return secrets.token_urlsafe(32)


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


class JobSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    kind: Nonblank
    rule_version: Nonblank
    model_version: Nonblank
    template_version: Nonblank


class ReportBody(BaseModel):
    """Versioned writer payload; F2 supplies storage, later features own sections."""
    model_config = ConfigDict(extra="forbid")
    sections: dict[str, JsonValue]


@dataclass(frozen=True)
class SavedRun:
    id: str
    created: float
    expires: float
    name: str | None = field(repr=False)
    birth_date: str = field(repr=False)
    birth_time: str = field(repr=False)


@dataclass(frozen=True)
class Claim:
    job_id: str
    token: str = field(repr=False)
    deadline: float
    run: str
    spec: JobSpec
    attempt: int = 1


class LeaseError(ValueError):
    """The job cannot accept this writer's result."""


class ExpiredJob(LeaseError):
    """The original request key has reached a terminal state."""


# V1 is the first on-disk version. Run IDs are random per save lifetime.
_SCHEMA = (
    "CREATE TABLE profiles(owner TEXT PRIMARY KEY)",
    """CREATE TABLE runs(
        id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES profiles(owner),
        snapshot_id TEXT NOT NULL, digest TEXT NOT NULL, created REAL NOT NULL, expires REAL NOT NULL,
        UNIQUE(owner,snapshot_id))""",
    """CREATE TABLE charts(run TEXT PRIMARY KEY REFERENCES runs(id) ON DELETE CASCADE,
        engine TEXT NOT NULL, chart_id TEXT NOT NULL, as_of TEXT NOT NULL, payload TEXT NOT NULL)""",
    """CREATE TABLE inputs(run TEXT PRIMARY KEY REFERENCES runs(id) ON DELETE CASCADE,
        payload TEXT NOT NULL)""",
    """CREATE TABLE jobs(id TEXT PRIMARY KEY, run TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
        request_key TEXT NOT NULL, spec TEXT NOT NULL, expires REAL NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('queued','running','completed','expired')),
        attempts INTEGER NOT NULL DEFAULT 0, token_hash TEXT, lease_end REAL, UNIQUE(run,request_key))""",
    """CREATE TABLE reports(id TEXT PRIMARY KEY, job TEXT NOT NULL UNIQUE REFERENCES jobs(id) ON DELETE CASCADE,
        payload TEXT NOT NULL, digest TEXT NOT NULL)""",
    "CREATE INDEX runs_expiry ON runs(expires)",
    "CREATE INDEX jobs_by_state ON jobs(state,expires)",
    "CREATE TABLE store_identity(id TEXT PRIMARY KEY)",
    "CREATE TABLE erasures.store_identity(id TEXT PRIMARY KEY)",
    "CREATE TABLE erasures.deleted(run TEXT PRIMARY KEY, erased REAL NOT NULL)",
)


class PrivateStore:
    """Every public record operation requires the owner's high-entropy bearer key."""

    def __init__(self, directory: Path, config: StorageConfig | None = None,
                 clock: Callable[[], float] = time.time):
        self.config = config or StorageConfig()
        self.clock = clock
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        if os.name == "posix" and directory.stat().st_mode & 0o077:
            raise PermissionError("Choose a private storage directory with mode 0700")
        self.db = directory / "runs.sqlite3"
        self.ledger = directory / "erasures.sqlite3"
        # Precreate both files without relying on the process-wide umask.
        for file in (self.db, self.ledger):
            os.close(os.open(file, os.O_CREAT | os.O_RDWR, 0o600))
            if os.name == "posix" and file.stat().st_mode & 0o077:
                raise PermissionError("Private store files require mode 0600")
        with self._transaction(migrate=True):
            pass

    @contextmanager
    def _transaction(self, *, migrate: bool = False) -> Iterator[sqlite3.Connection]:
        # Rollback journals allow an atomic commit across the two attached databases.
        with closing(sqlite3.connect(self.db, timeout=10, isolation_level=None)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA secure_delete=ON")
            db.execute("ATTACH DATABASE ? AS erasures", (str(self.ledger),))
            db.execute("BEGIN IMMEDIATE")
            try:
                if migrate:
                    self._migrate(db)
                self._cleanup(db, self.clock())
                yield db
                db.commit()
            except BaseException:
                db.rollback()
                raise

    @staticmethod
    def _migrate(db: sqlite3.Connection) -> None:
        for schema in ("main", "erasures"):
            if db.execute(f"PRAGMA {schema}.journal_mode").fetchone()[0] != "delete":
                raise RuntimeError("Private store requires rollback journals")
        versions = tuple(db.execute(f"PRAGMA {schema}.user_version").fetchone()[0]
                         for schema in ("main", "erasures"))
        if versions == (0, 0):
            for schema in ("main", "erasures"):
                if db.execute(f"SELECT 1 FROM {schema}.sqlite_master LIMIT 1").fetchone():
                    raise RuntimeError("Unrecognized private store schema")
            for statement in _SCHEMA:
                db.execute(statement)
            store_id = uuid4().hex
            for schema in ("main", "erasures"):
                db.execute(f"INSERT INTO {schema}.store_identity VALUES(?)", (store_id,))
                db.execute(f"PRAGMA {schema}.user_version=1")
        elif versions != (1, 1):
            raise RuntimeError("Unsupported or incomplete private store pair")
        matched = db.execute(
            "SELECT 1 FROM store_identity INNER JOIN erasures.store_identity USING(id)"
        ).fetchone()
        if not matched:
            raise RuntimeError("Deletion ledger belongs to a different store")

    def _cleanup(self, db: sqlite3.Connection, now: float) -> None:
        db.execute("""INSERT OR IGNORE INTO erasures.deleted
                      SELECT id, ? FROM runs WHERE expires<=?""", (now, now))
        db.execute("DELETE FROM runs WHERE id IN (SELECT run FROM erasures.deleted)")
        db.execute("DELETE FROM profiles WHERE NOT EXISTS(SELECT 1 FROM runs WHERE runs.owner=profiles.owner)")
        db.execute("""UPDATE jobs SET state='expired', token_hash=NULL, lease_end=NULL
                      WHERE state IN ('running','queued') AND
                      (expires<=? OR (lease_end<=? AND attempts>=?))""",
                   (now, now, self.config.max_attempts))
        db.execute("""UPDATE jobs SET state='queued', token_hash=NULL, lease_end=NULL
                      WHERE state='running' AND lease_end<=?""", (now,))

    def cleanup(self) -> None:
        with self._transaction():
            pass

    def save(self, owner: str, snapshot: ChartSnapshot) -> str:
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}", owner):
            raise ValueError("Use a generated private library key")
        data = snapshot.model_dump(mode="json")
        digest = _hash(_json(data))
        inputs = data["chart"].pop("input")
        owner_hash = _hash(owner)
        with self._transaction() as db:
            row = db.execute("SELECT id,digest FROM runs WHERE owner=? AND snapshot_id=?",
                             (owner_hash, snapshot.snapshot_id)).fetchone()
            if row:
                if row["digest"] != digest:
                    raise ValueError("Snapshot identity conflict")
                return row["id"]
            run = uuid4().hex
            now = self.clock()
            db.execute("INSERT OR IGNORE INTO profiles VALUES(?)", (owner_hash,))
            db.execute("INSERT INTO runs VALUES(?,?,?,?,?,?)",
                       (run, owner_hash, snapshot.snapshot_id, digest, now, now + self.config.saved_days * 86400))
            db.execute("INSERT INTO inputs VALUES(?,?)", (run, json.dumps(inputs)))
            db.execute("INSERT INTO charts VALUES(?,?,?,?,?)", (
                run, snapshot.engine_version, snapshot.chart_id, snapshot.as_of.isoformat(), json.dumps(data)))
            return run

    def list_runs(self, owner: str) -> list[SavedRun]:
        with self._transaction() as db:
            # Read display fields from the original owned input, including for existing v1 saves.
            rows = db.execute("""SELECT runs.id, created, expires,
                    json_extract(inputs.payload, '$.name') AS name,
                    json_extract(inputs.payload, '$.date_of_birth') AS birth_date,
                    json_extract(inputs.payload, '$.time_of_birth') AS birth_time
                FROM runs JOIN inputs ON inputs.run = runs.id
                WHERE runs.owner = ? ORDER BY created DESC, runs.id""", (_hash(owner),))
            return [SavedRun(**dict(row)) for row in rows]

    def saved_at(self, owner: str, run: str) -> datetime:
        with self._transaction() as db:
            row = db.execute("SELECT created FROM runs WHERE id=? AND owner=?", (run, _hash(owner))).fetchone()
            if not row:
                raise LookupError("Saved revision unavailable")
            return datetime.fromtimestamp(row[0], timezone.utc)

    def load(self, owner: str, run: str) -> ChartSnapshot:
        with self._transaction() as db:
            row = db.execute("""SELECT charts.payload, inputs.payload AS birth, digest FROM runs
                JOIN charts ON charts.run=runs.id JOIN inputs ON inputs.run=runs.id
                WHERE runs.id=? AND owner=?""", (run, _hash(owner))).fetchone()
            if not row:
                raise LookupError("Saved revision unavailable")
            data = json.loads(row["payload"])
            data["chart"]["input"] = json.loads(row["birth"])
            if _hash(_json(data)) != row["digest"]:
                raise ValueError("Saved revision integrity check failed")
            return ChartSnapshot.model_validate(data)

    def renew(self, owner: str, run: str) -> None:
        with self._transaction() as db:
            updated = db.execute("UPDATE runs SET expires=? WHERE id=? AND owner=?",
                                 (self.clock() + self.config.saved_days * 86400, run, _hash(owner)))
            if not updated.rowcount:
                raise LookupError("Saved revision unavailable")

    def delete(self, owner: str, run: str) -> None:
        with self._transaction() as db:
            db.execute("""INSERT OR IGNORE INTO erasures.deleted SELECT id,? FROM runs
                          WHERE owner=? AND id=?""", (self.clock(), _hash(owner), run))
            db.execute("DELETE FROM runs WHERE owner=? AND id=?", (_hash(owner), run))
            db.execute("DELETE FROM profiles WHERE owner=? AND NOT EXISTS(SELECT 1 FROM runs WHERE owner=?)",
                       (_hash(owner), _hash(owner)))

    def create_job(self, owner: str, run: str, spec: JobSpec, *, generation_id: UUID | None = None) -> str:
        with self._transaction() as db:
            row = db.execute("""SELECT chart_id,as_of,engine,snapshot_id,digest FROM runs
                JOIN charts ON charts.run=runs.id WHERE id=? AND owner=?""", (run, _hash(owner))).fetchone()
            if not row:
                raise LookupError("Saved revision unavailable")
            identity = [run, dict(row), spec.model_dump()]
            if generation_id is not None:
                identity.append(generation_id.hex)
            key = _hash(_json(identity))
            db.execute("""INSERT INTO jobs(id,run,request_key,spec,expires,state)
                          VALUES(?,?,?,?,?,'queued') ON CONFLICT(run,request_key) DO NOTHING""",
                       (uuid4().hex, run, key, spec.model_dump_json(),
                        self.clock() + self.config.job_lifetime_minutes * 60))
            return db.execute("SELECT id FROM jobs WHERE run=? AND request_key=?", (run, key)).fetchone()[0]

    @staticmethod
    def _job(db: sqlite3.Connection, owner: str, job_id: str) -> sqlite3.Row:
        row = db.execute("""SELECT jobs.* FROM jobs JOIN runs ON runs.id=jobs.run
                            WHERE jobs.id=? AND runs.owner=?""", (job_id, _hash(owner))).fetchone()
        if not row:
            raise LookupError("Report job unavailable")
        return row

    def pending_jobs(self, owner: str) -> list[str]:
        """Rediscover claimable work after restart under the unlocked library."""
        with self._transaction() as db:
            return [row[0] for row in db.execute(
                """SELECT jobs.id FROM jobs JOIN runs ON runs.id=jobs.run
                   WHERE owner=? AND state='queued' ORDER BY jobs.rowid""", (_hash(owner),)
            )]

    def claim(self, owner: str, job_id: str) -> Claim | None:
        with self._transaction() as db:
            job = self._job(db, owner, job_id)
            if job["state"] != "queued":
                return None
            token = secrets.token_urlsafe(32)
            deadline = min(self.clock() + self.config.lease_seconds, job["expires"])
            db.execute("""UPDATE jobs SET state='running', attempts=attempts+1,token_hash=?,lease_end=?
                          WHERE id=?""", (_hash(token), deadline, job_id))
            return Claim(job_id, token, deadline, job["run"], JobSpec.model_validate_json(job["spec"]),
                         job["attempts"] + 1)

    def complete(self, owner: str, claim: Claim, body: ReportBody, *, revision_id: UUID | None = None) -> str:
        payload = _json(body.model_dump(mode="json"))
        digest = _hash(payload)
        with self._transaction() as db:
            job = self._job(db, owner, claim.job_id)
            if job["token_hash"] != _hash(claim.token):
                raise LeaseError("Lease is no longer valid")
            if job["state"] == "completed":
                report = db.execute("SELECT id,digest FROM reports WHERE job=?", (claim.job_id,)).fetchone()
                if report["digest"] == digest:
                    return report["id"]
                raise LeaseError("A different result already completed this job")
            if job["state"] != "running" or self.clock() >= job["lease_end"]:
                raise LeaseError("Lease is no longer valid")
            report_id = (revision_id or uuid4()).hex
            db.execute("INSERT INTO reports VALUES(?,?,?,?)", (report_id, claim.job_id, payload, digest))
            db.execute("UPDATE jobs SET state='completed', lease_end=NULL WHERE id=?", (claim.job_id,))
            return report_id

    def expire_job(self, owner: str, job_id: str) -> None:
        with self._transaction() as db:
            self._job(db, owner, job_id)
            db.execute("""UPDATE jobs SET state='expired',token_hash=NULL,lease_end=NULL
                          WHERE id=? AND state IN ('queued','running')""", (job_id,))

    def list_reports(self, owner: str, run: str, kind: str | None = None) -> list[str]:
        with self._transaction() as db:
            rows = db.execute("""SELECT reports.id FROM reports JOIN jobs ON jobs.id=reports.job
                JOIN runs ON runs.id=jobs.run WHERE owner=? AND runs.id=?
                AND (? IS NULL OR json_extract(jobs.spec, '$.kind')=?) ORDER BY reports.rowid""",
                              (_hash(owner), run, kind, kind))
            return [row[0] for row in rows]

    def completed_report(self, owner: str, job_id: str) -> str | None:
        with self._transaction() as db:
            job = self._job(db, owner, job_id)
            if job["state"] == "expired":
                raise ExpiredJob("Report job expired. Request a new revision.")
            row = db.execute("SELECT id FROM reports WHERE job=?", (job_id,)).fetchone()
            return row["id"] if row else None

    def export_report(self, owner: str, report_id: str, run: str | None = None) -> str:
        with self._transaction() as db:
            row = db.execute("""SELECT reports.payload,reports.digest,jobs.spec,jobs.request_key,
                runs.snapshot_id,charts.engine,charts.as_of,charts.chart_id FROM reports
                JOIN jobs ON jobs.id=reports.job JOIN runs ON runs.id=jobs.run
                JOIN charts ON charts.run=runs.id WHERE reports.id=? AND runs.owner=?
                AND (? IS NULL OR runs.id=?)""",
                             (report_id, _hash(owner), run, run)).fetchone()
            if not row:
                raise LookupError("Saved report unavailable")
            if _hash(row["payload"]) != row["digest"]:
                raise ValueError("Report integrity check failed")
            return _json({"report_id": report_id, "snapshot_id": row["snapshot_id"], "chart_id": row["chart_id"],
                          "as_of": row["as_of"], "engine": row["engine"], "versions": json.loads(row["spec"]),
                          "request_key": row["request_key"], "digest": row["digest"],
                          "body": json.loads(row["payload"])})

    def report_section(self, owner: str, run: str, report_id: str, kind: str, section: str) -> dict:
        record = json.loads(self.export_report(owner, report_id, run))
        if record["versions"]["kind"] != kind:
            raise LookupError("Saved report unavailable")
        body = record["body"]["sections"][section]
        if (body["revision_id"], body["chart_id"], body["snapshot_id"]) != (
            report_id, record["chart_id"], record["snapshot_id"]
        ):
            raise ValueError("Saved revision identity conflict")
        return body


if __name__ == "__main__":
    from astai.storage_config import storage_config, storage_directory

    directory = storage_directory()
    if (directory / "runs.sqlite3").exists():
        PrivateStore(directory, storage_config())  # migration and expiration on open
