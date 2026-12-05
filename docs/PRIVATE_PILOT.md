# Private pilot verification · F7

**Conditional for a single-user, offline pilot.** Both birth-entry paths, both report families, exports, recovery and erasure passed on a fresh install. The current catalogue releases calculated facts, period context, omissions and reflection exercises. All 11 career rules and eight life rules await named domain decisions. Reader usefulness and live-provider quality remain open.

F6 passed the owner's desktop check and fast-forwarded to `main` at `cc34d4a`. The F7 branch is `release/career-pilot`. The application tested is that accepted F6 code. Commit `9b9bb83` adds the two recovery rehearsals, `cd9c9e8` adds the strict-ephemeris endpoint check and `66a7b3c` adds the independent deep-period reference and checks the restored database before it is reopened. F6 visual acceptance covers the import interaction.

## December reader revision

The revised downloads start from the same F7 calculation at `4962688`. Both reports open with the D1 and D9 North Indian charts. In the Pune example, the career question and D10 are on page 1 of the career guide. The work chapter and D10 are on page 2 of the life overview. The PDFs are reader deliverables. The saved snapshot, house tables, source pointers and rule records support audit and future retrieval. [Career guide](examples/career-guide.pdf) · [Life overview](examples/life-overview.pdf)

For this round, read those two pages and describe the chart observation, one practical action and the decision to keep open. An astrologer can then examine the three career cases and the work chapter’s matching case and counterexample. Each case identifies its proposed rule, evidence, source and limit. Record a named decision for the exact rule revision before promoting a reading. [Review worksheet](examples/chart-first-review.txt)

The fictional Pune examples use Moshier. In **Natal charts → Planetary positions**, Mercury’s star, sub and sub-sub lords are Rahu, Mars and Rahu. In **Lagna (D1)**, Mercury carries R and C, and Saturn carries Db. Both annexes include the natal table and the two KP New tables available under **Charts and periods → KP system**. Each full report and standalone annex share a revision ID. [Career technical annex](examples/career-annex.pdf) · [Life technical annex](examples/life-annex.pdf)

## Original F7 human evaluation

1. **Product reader.** Open each of the 60 coded guides in `blind/`. In a private copy of the ratings sheet, record the code and reviewer, then score clarity, specificity, practical value and handling of uncertainty from 1 to 5. Use 1 for unusable, 3 for usable with revision and 5 for clear and usable as written. Give a concrete reason and record any critical error. Separately read the ordinary pilot career and life PDFs with the review gates in effect and record whether the omissions and practical exercises are understandable.
2. **Domain reviewer.** Independently read the same coded guides. For each code check the cited facts and source, the placement/house method and any counterevidence. Record scores, written reasons and critical errors. For each proposed production rule, compare its stated predicate, finding and limit with its source, one positive case and one counterexample. Record approve, revise or withhold against its ID, revision and digest with reviewer and decision reference. The four approvals used to exercise the writer comparison exist only in its test process. [Career source inventory and cases](CAREER_LEDGER.md) · [Life rules and worked cases](LIFE_OVERVIEW.md)
3. **Coordinator.** Keep the adjudication key separate until both reviewers finish. Join ratings by code, group by candidate and calculate each dimension's median. Pass the human-fit gate with a median of at least 4/5 per dimension and zero critical factual errors. A missed contradiction, invented placement or unsupported definitive career prediction needs correction and another review. Promote only individually signed rules with matching digests. Product ratings do not approve rules. Live quality requires real candidate runs.

Generate the blind material from the repository root with `python evaluation/career_guide.py --output /path/to/new-private-review`. Give each reviewer `blind/` and their own copy of `ratings.csv`. Keep `adjudication-key.json` with the coordinator. The desktop handoff also provides separate reader and domain sheets and a 19-row rule decision sheet.

## Requirement-to-evidence record

In a fresh Python 3.11 virtual environment, install with `python -m pip install -e ".[dev]"`. Use `python -m pytest -q` for the full suite. In the table, `pt` means `python -m pytest -q` from the repository root. CI runs this suite on Python 3.11. All technical checks below were run by Codex.

| Requirement | Tested commit | Method and fixture | Replay command or procedure | Observed result | Reviewer |
|---|---|---|---|---|---|
| Clean install and health | `cc34d4a`, `66a7b3c` | Empty venv, CPython 3.11.18, Linux | `python -m pip check` and `pt`. FastAPI `GET /health` and Streamlit `/_stcore/health` | 203 base, 207 candidate tests. Dependency check and both health checks passed. One Starlette TestClient deprecation warning. | Engineering |
| Independent and boundary checks | `66a7b3c` | Published AstroSage tables, J2000 Lahiri anchor, native Sripati comparison, 2015 reduction fixture, five-level Vimshottari reference, 100 fictional charts (seed 1701), DST fold/gap and half-open dasha/varga edges | `pt tests/test_calculator.py tests/test_v03.py tests/test_v05_core.py tests/test_v05_integration.py tests/test_vargas_v04.py tests/test_ashtakavarga_v06.py tests/test_ashtakavarga_v07.py tests/test_astrosage_saswad_2000.py tests/test_chart_snapshot.py` | All 16 vargas exercised, 12 signs covered, raw SAV total 337. All ten MD through Prana endpoints matched the independent rational-day calculation at 365.25 days/year. The chart replay uses Moshier. | Engineering |
| Both intake routes and export parity | `cc34d4a` | Fresh Firefox sessions, Pune leap-day chart, fictional two-page PDF, pinned instant. Compare all eight initial downloads to their displayed and saved revisions. Open the full life evidence table on both routes and compare its rows directly to fresh PDFs. | Browser steps below and `pt tests/test_pdf_intake.py tests/test_life_overview.py tests/test_career_guide.py` | Chart and both report contents matched across routes. All 11 career and 22 life evidence keys and values on screen matched their respective PDF and annex. Dates, chart IDs, snapshot IDs and report IDs matched. | Engineering |
| Usability of the chart, long tables and PDFs | `cc34d4a` | Firefox 158 keyboard activation, D60 chart/table and three period selectors. Raster inspection of fresh exports | Browser steps below. Open career guide p. 4, life report p. 8, life annex p. 22 for this fixture | Table headers repeated, calendar times stayed in the columns, D60 diagram and all 12 house rows were legible. Full and annex PDFs were 5/3 pages for career and 25/22 for life. | Engineering |
| Writer grounding, outages and redaction | `cc34d4a` | Seed 40261, 12 held-out packets, independent raw-chart adjudication. Local HTTP mocks for timeout, 429, false claims and rejected drafts. | `python evaluation/career_guide.py --output /path/to/new-private-review` and `pt tests/test_career_guide.py` | 60/60 outputs passed the fact and rule checks. Timeout fell back and 429 retried within budget. Request-body checks excluded identity, birth details, coordinates and chart IDs. | Engineering. Human ratings open |
| Strict ephemeris | `cd9c9e8` | Empty ephemeris directory, fictional Pune birth, API | `pt tests/test_chart_snapshot.py -k strict_mode` | All four chart/snapshot/guide/life routes returned HTTP 503 in strict mode. The permitted local calculation identified Moshier. | Engineering |
| Isolation, retention and logs | `cc34d4a` | Two independent libraries, wrong key, idle session, stale selection, F6 discard. Check actual browser server log for fictional birth values and filename. | `pt tests/test_private_library_ui.py tests/test_pdf_intake.py` and browser steps | Wrong key exposed no revisions. Two new sessions rejected the erased keys. The log check found no tested personal fields or upload filename. | Engineering |
| Erasure during generation | `9b9bb83` | A second connection deletes an owned chart while a successful mock provider response is held in flight | `pt tests/test_career_guide.py -k erasing_a_chart` | Pending writer failed to publish. Reopening exposed no chart, prior report, new report or pending job. | Engineering |
| Backup, expiry and rollback | `66a7b3c`, F6 `cc34d4a` | Three fictional owners, older content, latest matching erasures ledger, staged restore. Separate GnuPG drill used a disposable key and a dated encrypted backup. | `pt tests/test_private_store.py -k 'restore or expiry'` and recovery commands below | Deleted and expired records stayed erased, surviving chart and report matched. Seven-day-old content and missing, unreadable or unrelated ledgers were refused without leaving a plaintext stage. Fresh F6 checkout passed 203 tests and returned HTTP 200 for the surviving PDF and 404 for both removed reports against the staged database. | Engineering |

Local versions were Streamlit 1.68.0, FastAPI 0.165.1, HTTPX 0.29.0, Pydantic 2.14.4, pyswisseph 2.10.3.2 (engine 2.10.03), pypdf 7.2.0, ReportLab 4.5.1, tzdata 2026.6 and pytest 9.2.0. The age check below implements the pilot's seven-day backup policy. Saved runs have a separate 30-day deadline.

## Browser replay

From the project root, start an isolated session with these commands. Use an empty, private directory for fictional charts.

```sh
export ASTAI_STORE_DIR="$(mktemp -d)"
export ASTAI_CONFIG="$PWD/config/astai.toml"
export ASTAI_EPHE_PATH=''
export SE_EPHE_PATH="$(mktemp -d)"
python -m streamlit run streamlit_app.py --server.address=127.0.0.1 --server.port=8517 --browser.gatherUsageStats=false
```

1. Open `http://127.0.0.1:8517`. Enter `Pilot PDF`, `29/02/2000` and `00:00:01`. Press Enter on the time field. Choose Maharashtra → Pune, leave the city reference selected and choose **Calculate Kundali**. Set **Analysis instant** to `2026-12-01T00:00:00+00:00` and press Enter. Expect Pune at `18.520400°, 73.856700°`, Moshier, and a calculation ID beginning `942c1dee6ae3` with the versions above.
2. Choose **Generate career guide**, then **Prepare PDF downloads**. Download the guide and technical annex. Under **Life overview**, generate the overview, expand **Life overview evidence and methods**, choose **Prepare life overview PDFs** and download both files. The same chart, analysis instant and each report's own revision appear on screen and in its two files. Both reports show D1.H10 in Leo, lord Sun, empty. The expanded life table has 22 facts. Under **Charts and periods → Divisions and strength**, the D60 diagram and 12-row table show Capricorn rising. Under **Calendar and periods → Vimshottari**, the MD/AD/PD selectors are available.
3. Choose **Save on this device**, **Show recovery key**, then **Lock library and clear session**. In a new tab, use **Reopen a saved library → Unlock saved charts → Open saved chart**. **Export saved revision** offers the same chart and both report revisions. Choose **Delete saved chart and reports**. In another fresh tab try the same key. Expect “No saved charts are available for that key.”
4. Repeat in a new session using **Import birth details** and the fictional file. The intake form should show the natal values from page 2 before calculation. Leave the city coordinates selected, choose **Confirm and calculate Kundali**, pin the same instant and repeat steps 2–3. The chart snapshot and substantive report contents match the manual route. Each new generation has its own revision and timestamp. [Fictional upload](examples/birth-details.pdf)

## Writer and release decisions

| Candidate | Runs | Local p50 / p95 | External requests and spend | Decision |
|---|---:|---:|---|---|
| Deterministic career writer | 12 | 1 / 2 ms | 0 requests, 0 tokens, USD 0 | Available for offline use. These timings cover guide generation. |
| `glm-5.3-flash` with local mock | 24 | 2 / 3 ms | 0 external requests, USD 0 | 24 mock drafts accepted with no retries. Live quality, latency and billed cost unmeasured. |
| `glm-5.3` with local mock | 24 | 2 / 3 ms | 0 external requests, USD 0 | Same outcome. Each mock candidate supplied 28,800 input and 21,600 output fixture tokens across 24 runs. |

| Open gate | Owner and required evidence | Release consequence |
|---|---|---|
| Rule fidelity and usefulness | Domain reviewer records individual decisions. Product reader completes the blinded scoring above. | Keep unsigned interpretations withheld and the pilot conditional. |
| Live writer | Product owner authorizes standard API spend and reviews provider data terms. Evaluation coordinator compares identical held-out cases, paid receipts, accepted drafts and human scores. Budget is at most USD 0.10 per accepted guide and p95 at most 90 seconds. | Keep `[writer].enabled = false` for this pilot. |
| Numerical scope | The Saswad comparison uses the printed 18°32′ N, 74°00′ E and 13:37 IST with the pinned Swiss DE441 files. All planetary lord chains agree. Cusps 3 and 9 have computed SS Saturn and printed SS Jupiter. Vendor deep-period dates require its year convention. The reduction fixture uses a vendor-specific Ekadhipatya convention. | Release the calculated KP New positions with their recorded offsets. KP significators and timing, Jaimini, aggregate Shadbala and specialist predictions remain outside the release. [Reference comparison](ASTROSAGE_COMPATIBILITY.md) · [Period methods](DASHA_METHODS.md) · [Reduction methods](ASHTAKAVARGA_REDUCTIONS.md) |
| Rights and shared hosting | Release owner verifies rights to any classical passage or translation before promoting or distributing an affected rule. Record the Swiss licensing decision, wrapper rights, rights to redistribute supplied samples and provider terms before enabling external use. Astrodienst publishes AGPL and professional options, and the installed wrapper lists AGPLv3. The pilot writes original report text. | Shared deployment stays blocked pending rights, verified identity/tenant isolation, encrypted persistence and backups, retention/erasure ownership and separate authorization. [Rule-source inventory](CAREER_LEDGER.md) · [Swiss licensing](https://www.astro.com/swisseph/swephinfo_e.htm) · [Wrapper licence](https://pypi.org/project/pyswisseph/2.10.3.2/) · [Z.ai additional API terms](https://docs.z.ai/legal-agreement/terms-of-use) |

## Local operation and recovery

The default app binds loopback, keeps work session-only until explicitly saved and clears idle sessions after 30 minutes. Real-user storage requires an access-controlled encrypted device. SQLite files and exported downloads contain readable private data. A recovery key opens its local library. Keep it off the scoring sheets. [Storage and job lifecycle](PRIVATE_STORE.md) · [Pilot configuration](../config/astai.toml)

**Backup.** Stop all processes that access the store. Set `ASTAI_STORE_DIR` to the absolute private library path, `ASTAI_BACKUP_DIR` to the protected content vault, `ASTAI_LEDGER_DIR` to the separate protected ledger location and `ASTAI_BACKUP_RECIPIENT` to the verified GnuPG recipient fingerprint. Refresh the authoritative ledger copy after erasures and expirations. Retain it beyond the lifetime of all restorable content backups. Run the blocks in Bash with the project environment active.

```bash
set -eu
umask 077
: "${ASTAI_STORE_DIR:?}" "${ASTAI_BACKUP_DIR:?}" "${ASTAI_LEDGER_DIR:?}" "${ASTAI_BACKUP_RECIPIENT:?}"
test -s "$ASTAI_STORE_DIR/runs.sqlite3"
test -s "$ASTAI_STORE_DIR/erasures.sqlite3"
mkdir -p "$ASTAI_BACKUP_DIR" "$ASTAI_LEDGER_DIR"
ledger_stage=$(mktemp -d "$ASTAI_LEDGER_DIR/next.XXXXXXXX")
gpg --batch --output "$ledger_stage/current.gpg" --encrypt --recipient "$ASTAI_BACKUP_RECIPIENT" "$ASTAI_STORE_DIR/erasures.sqlite3"
mv "$ledger_stage/current.gpg" "$ASTAI_LEDGER_DIR/current.gpg"
rmdir "$ledger_stage"
content="$ASTAI_BACKUP_DIR/runs-$(date -u +%s).gpg"
gpg --batch --output "$content" --encrypt --recipient "$ASTAI_BACKUP_RECIPIENT" "$ASTAI_STORE_DIR/runs.sqlite3"
```

**Restore.** Select the original timestamped ciphertext from the trusted vault. Vault rotation must expire private content copies after seven days. Verify that `current.gpg` is the latest matching ledger, including erasures since that backup. A matching store ID alone cannot prove freshness. If the authoritative ledger is lost or stale, stop recovery. Set `ASTAI_CONTENT_BACKUP` to the selected absolute file and `ASTAI_RESTORE_PARENT` to a protected, encrypted working directory. Restore to a new directory while writers are stopped.

```bash
set -eu
umask 077
: "${ASTAI_CONTENT_BACKUP:?}" "${ASTAI_LEDGER_DIR:?}" "${ASTAI_RESTORE_PARENT:?}"
name=${ASTAI_CONTENT_BACKUP##*/}
[[ "$name" =~ ^runs-([0-9]{10})\.gpg$ ]]
captured=${BASH_REMATCH[1]}
now=$(date -u +%s)
(( captured <= now && now - captured < 604800 ))
restored=$(
    set -eu
    stage=$(mktemp -d "$ASTAI_RESTORE_PARENT/restore.XXXXXXXX")
    trap 'rm -rf -- "$stage"' EXIT
    trap 'exit 1' HUP INT TERM
    gpg --output "$stage/erasures.sqlite3" --decrypt "$ASTAI_LEDGER_DIR/current.gpg"
    gpg --output "$stage/runs.sqlite3" --decrypt "$ASTAI_CONTENT_BACKUP"
    chmod 600 "$stage/"*.sqlite3
    ASTAI_STORE_DIR="$stage" python -m astai.private_store
    printf '%s\n' "$stage"
    trap - EXIT HUP INT TERM
)
```

Open the staged store offline with `ASTAI_STORE_DIR="$restored" python -m streamlit run streamlit_app.py --server.address=127.0.0.1`. Verify a known surviving revision, and that known deleted and expired revisions are unavailable. Switch the local launcher's store path only after this check. A failed restore removes its own temporary directory. If the process or device lost power, the operator must dispose of any incomplete stage on the encrypted volume before use. The device operator owns vault rotation, access and ledger freshness.

**Code rollback.** The F6 rehearsal at `cc34d4a` covered F6-format reports. Schema v1 describes the SQLite tables. The saved career and life payloads also have reader-specific fields. Use this KP reader for a restored library containing chart-first, natal-position or KP report revisions, including their PDF exports. It also opens older revisions. A pre-KP reading retains its original coverage, and the KP system can project a separate worksheet from the owned chart.

For an F6 rollback, stop the app and select an empty private directory or a recovered store known to contain only F6-readable reports. Set `ASTAI_SELECTED_STORE` to that directory and verify the surviving reports with the F6 reader before switching the launcher. Keep a mixed or newer library with the current reader.

```sh
: "${ASTAI_SELECTED_STORE:?Set the verified store or an empty private directory}"
export ASTAI_STORE_DIR="$ASTAI_SELECTED_STORE"
checkout=$(mktemp -d)/source
git worktree add --detach "$checkout" cc34d4ad3dbfa83a4703c8a87955034d2c06114a
cd "$checkout"
python3.11 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
export ASTAI_CONFIG="$PWD/config/astai.toml"
ASTAI_STORE_DIR="$(mktemp -d)" .venv/bin/python -m pytest -q
.venv/bin/python -m streamlit run streamlit_app.py --server.address=127.0.0.1
```
