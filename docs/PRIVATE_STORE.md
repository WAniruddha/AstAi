# F2 private report store

Accepted integration base: `d74561f`. The Streamlit app opens on loopback with session-only intake. Calculating, editing, viewing and downloading an unsaved snapshot create no database. The active chart lives in that session. The sole shared Streamlit resource holds a database path, retention policy and cleanup thread.

## Save and reopen

1. Calculate a chart, select the analysis instant, and choose **Save on this device** in the sidebar. The saved revision is the confirmed chart shown in the results area. An incomplete draft stays separate.
2. Choose **Show recovery key** and keep the generated key privately. Each new library gets a random 256-bit bearer credential. The store records its SHA-256 digest. Possession grants access to that library on this installation.
3. In a fresh session choose **Reopen a saved library**, enter the key, unlock it and choose a **Saved revision** by alias, birth date and time, and UTC save time. The short ID distinguishes otherwise identical labels. Select **Open saved chart** to restore the confirmed birth details, coordinate settings and original analysis instant. The picker stays on the revision you opened. Subsequent edits show a warning until recalculation. Select **Export saved revision** to download the owned chart or an available report as JSON. The regular evidence download also works for ephemeral charts.
4. **Renew saved chart** extends its expiry. **Delete saved chart and reports** erases that revision with all its inputs, facts, report jobs and results. **Lock library and clear session** clears the active chart, key and draft. Downloads already on the user's device are under their control.

## Retention and deployment

[Configuration](../config/astai.toml) defaults to 30 minutes idle, 30 days per saved revision, 120-second leases, three claim attempts, a 60-minute absolute job deadline and a 60-second cleanup interval. Set `ASTAI_CONFIG` for an alternative TOML and `ASTAI_STORE_DIR` for a dedicated storage directory. The default directory is `~/.local/share/astai/private`. Unknown settings and inconsistent intervals fail validation. The repository Streamlit config binds loopback and sets the disconnected-session retention window to zero.

Idle state is checked at user interaction and on a periodic session timer. Resetting also replaces widget identities so an old form cannot repopulate personal details. A disconnected browser session is eligible for framework eviction immediately; a server restart loses all ephemeral state. Saved deadlines use UTC epoch seconds. Reading, duplicate saving and job submission do not renew a revision. Retention runs on store open, each operation, and periodically while the initialized Streamlit process is running. If the app is offline, the next open applies missed expirations before returning data. To clean an existing store headlessly, run `python -m astai.private_store` with the same configuration and directory.

This is a single-user private-device pilot. Use an access-controlled OS account on an encrypted device. New directories and database files use POSIX modes 0700 and 0600. SQLite stores the saved input and output in readable form to the OS owner. The recovery key scopes application operations. Shared hosting requires authenticated accounts, tenant controls, encrypted transport/storage, protected backups and operational ownership.

## Data and recovery

Migration v1 creates the first durable schema. F1 produced session objects and downloadable JSON only. A fresh database pair is migrated transactionally, existing v1 is reopened, and unknown versions or mismatched identities fail closed. Runs own a separate input row and the remaining F1 snapshot. This preserves exact input, computed content, source pointers, provenance, actual engine configuration, content hashes and the pinned analysis instant. The unlocked picker reads the alias and birth date and time from each owned input. The run table stores identifiers, a digest and lifecycle timestamps. Owner-scoped service methods append chart and report revisions; only retention and job state can change. Deleting the run cascades through the private data. There are no uploaded source documents or separate export files in F2.

- `runs.sqlite3` contains private records. `erasures.sqlite3` is a separately retained deletion ledger containing random run IDs and deletion times. Both carry the same store identity. SQLite's attached-database rollback-journal transaction commits the tombstone and cascade together. Secure deletion is enabled for the content database.
- For backup, stop writers or use a consistent SQLite backup. Encrypt backups. Apply a separate backup expiry (suggested maximum seven days) and protect the latest ledger separately. Backup storage and rotation are operator responsibilities in this pilot.
- For restore, stop the app and workers, restore the private database with mode 0600 beside the **latest matching ledger**, then run `python -m astai.private_store` before starting the app. Cleanup removes tombstoned runs, expired runs and dependent records. Restoring an old copy of both files can lose newer erasure decisions. If the latest ledger is lost, a safe restore cannot be verified. Keep deletion records for at least the lifetime of every restorable backup; F2 retains the non-content ledger indefinitely.
- Browser exports are generated from an owner-checked lookup and delivered inline in the requesting session. The application emits no birth fields, key, prompts or report content to logs. Device backups, exported files and filesystem snapshots need their own access and retention policy.

## Report job service

`PrivateStore.create_job(owner, run, JobSpec(...))` binds a job to an owned immutable revision. The idempotency key incorporates the saved run, chart/input revision, snapshot hash, UTC analysis instant, engine, kind, rule version, model version and template version. The unique constraint and write transaction coalesce concurrent submissions. Changing content under an existing snapshot identity fails the integrity check. Reads and exports also check content digests.

`pending_jobs(owner)` rediscovers claimable work after unlocking. `claim(owner, job_id)` issues a new token, run ID, writer spec and deadline. Workers load the snapshot through the same owner scope. A crash leaves a lease which becomes claimable at its deadline, up to the configured attempt limit. `complete(owner, claim, body)` commits exactly one report. Retrying the same successful token and content returns the existing report ID. Stale tokens, changed content and late writes to deleted runs fail. `expire_job` explicitly ends outstanding work. Exhausted or expired jobs stay terminal for that request key. Completed reports remain accessible until the containing revision expires or is deleted. F2 supplies the worker contract; the career writer belongs to F4.

## Verification

Run `python -m pytest -q tests/test_private_store.py tests/test_private_library_ui.py` for migration, atomic rollback, duplicate submission, lease fencing, version changes, ownership, restore/expiry and the Streamlit save/reopen/export/delete flow. The tests use isolated temporary devices, fictional births and injected time for deadline checks. Run `python -m pytest -q` for the calculator and evidence regressions as well.
