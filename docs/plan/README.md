# AstAI career-first release plan

Planning baseline: 1 December 2026, origin/main at 02abeb4. Start with an India-first, single-user private pilot in the existing Streamlit interface. The first finished journey is birth details → calculated chart → detailed career guide → inspect evidence → download. A general reading and chart explorer share that calculation. Employment, relationship status, goals, specialist life-domain tabs and conversational memory belong to later releases.

[Sample review and calculation coverage](coverage.md) · [System design and verification](design.md) · [Feature prompts in execution order](feature-prompts.md) · [Provider and retrieval research](research.md)

## F2 handoff · paused 2 December 2026

Resume on `feat/private-report-store`. The accepted F1 commit on `main` is `d74561f`. F2 implementation and visual review used `53d1e60`. **Final owner approval to merge F2 into main is pending.** Keep follow-up work on the feature branch and wait for the owner to resume before starting further development.

At the pause, 96 tests passed and the Python 3.11 branch CI passed. The visual review reran 16 focused checks. Firefox reopened a fictional chart, downloaded a matching snapshot, and deleted the saved revision. [CI run](https://github.com/WAniruddha/AstAi/actions/runs/46712302928) · [Storage and recovery walkthrough](../PRIVATE_STORE.md)

**Pick up with the two-revision walkthrough.** Save the same fictional alias with two birth times a minute apart, lock the library, reopen it with its recovery key, export one revision, and delete one. Check that the intended revision survives. Use the walkthrough to decide which UX changes to make:

- A successful reopen displays the correct saved chart beside a blank intake form and an incomplete-birthplace warning. Inspect the sidebar birth controls in `streamlit_app.py`.
- The saved revision picker displays an opaque ID and expiry. Check whether the user can identify the intended birth time before opening, exporting or deleting it. Deletion acts on the first click. The library controls are in `src/astai/private_ui.py`.
- At a 500 px viewport the library sits behind the sidebar chevron. Check whether a first-time user can find it.

If the local review instance has stopped, launch an isolated copy from this branch with `ASTAI_STORE_DIR="$(mktemp -d)/library" streamlit run streamlit_app.py --server.port 8502`. After any approved edits, rerun `python -m pytest -q`, repeat the walkthrough, and request the owner's merge decision before proceeding to F3.

## Original planning baseline

The original build order in [the architecture](../ARCHITECTURE.md) was provenance, deterministic calculations, independent verification, knowledge retrieval, LLM interpretation, then product interfaces. FastAPI and the Streamlit lab already exercise the early layers. The original next milestones were Ashtakavarga → Shadbala/Bhava Bala → KP → Jaimini/Arudha/Upagrahas. The career prompt later supplied a specification for what those layers could produce.

The package on main is v0.7. The India intake and 16 vargas landed through v0.5.1. Commits 1a8807f and 7edc49a added raw Ashtakavarga and audited reductions. The 24 November roadmap review predates both sample PDFs, added in 969632f and 02abeb4. Main has nine inspection tabs, a calculation API and reference fixtures. It has no saved-report lifecycle, career inference service or general report generator. Draft [PR 7](https://github.com/WAniruddha/AstAi/pull/7), head 0f3fba1 at review, carries Sthana, Dig and Naisargika work. Review its geometry, conventions, fixtures and UI separately. A partial strength table cannot supply aggregate Shadbala or Bhava Bala.

The change in build order is deliberate. Freeze the validated facts required for a career reading and deliver that journey while specialist calculations mature independently. A new system becomes available to reports through a versioned evidence contract. This makes each release useful without describing unfinished methods as available.

## Calendar and decisions

Assume ten focused working days within fourteen calendar days, one primary implementer and daily access to someone who can review interpretive rules. Target a demonstrable private pilot by the end of day 7.5. Reserve the final days for validation and fixes. Estimate assumes local use, English, existing UI, and at least one licensed or original rule set. Track actual throughput after days 2 and 5.

| Day | Branch and result | Gate before moving on |
|---|---|---|
| 1 | F1 capability contract, synthetic cases, career projection | Same chart replay, validated D10 facts and omissions visible |
| 2 | F2 run store and restartable report jobs | Reload, isolate, expire, erase, retry and race tests |
| 3 | F3 original career rules and evidence ledger | Reviewer approves named sources, derivations and three worked cases |
| 4–5 | F4 offline and live career writer, evaluator, export path | One complete guide, traceable claims, offline and live results reported separately |
| 6 | F5 general life-course report and chart navigation | Three user-visible destinations, report and appendix agree |
| 7–7.5 | F6 supported PDF intake | Confirm extracted fields, replay manual equivalent, recover from a partial import |
| 8–9 | F7 release verification, accessibility, persistence and deletion rehearsal | Independent chart check, guide review and end-to-end smoke on clean install |
| 10 | Fix or revert failed slices, rerun release suite; record residual coverage | Tag a candidate only after accepted evidence; authorize hosting separately |

Day 1 owner decisions: confirm pilot audience and retention defaults, nominate the domain reviewer, identify rights to rule sources and Swiss deployment, and arrange a standard inference API key if a live comparison is wanted. Keep the offline report operational while those decisions are pending. Day 5 fallback: if prose quality fails, ship the reviewed rule-based guide internally and continue shadow evaluation. If capacity ends at day 7.5, spend the last session validating intake → chart → guide → delete. Defer import beyond the supported text template, cosmetic layout parity and specialist overlays first. Broad multi-school calculation parity, public accounts and a production launch need additional milestones.

## After the pilot

1. Complete the verified strength profiles and launch the KP track (subdivisions, then significators, then timed overlays). Reuse the chart explorer to make methods inspectable before enabling career claims. Implement remaining dashas and special systems as separate method releases against the inventory.
2. Extend the general report chapter by chapter. Add relationship, finances and health as opt-in modules with separate rule packs, reviewers and evaluation suites. Add optional context fields when a specific module uses them.
3. Add authenticated accounts, tenant-scoped storage, restore drills and operational ownership before shared hosting. Add document retrieval when rule coverage demands it. Introduce a consented chat interface last, reading a selected immutable report with separate, erasable conversation history.
4. After release, track calculation errors, unavailable sections, PDF corrections by field, report completion, rejected model claims, latency and cost per accepted guide. Collect opt-in usefulness feedback without logging chart contents. A new model, ruleset or methodology reruns the same held-out evaluation before promotion.
