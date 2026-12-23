# AstAI career-first release plan

Planning baseline: 1 December 2026, origin/main at 02abeb4. Start with an India-first, single-user private pilot in the existing Streamlit interface. The first finished journey is birth details → calculated chart → detailed career guide → inspect evidence → download. A general reading and chart explorer share that calculation. Employment, relationship status, goals, specialist life-domain tabs and conversational memory belong to later releases.

[Sample review and calculation coverage](coverage.md) · [System design and verification](design.md) · [Feature prompts in execution order](feature-prompts.md) · [Provider and retrieval research](research.md)

## F2 handoff · private report store

F2 adds opt-in local save, reopen, export and deletion on the accepted F1 base (`d74561f`). The 2 December review fixed the blank intake and misleading birthplace warning on reopen. The revision picker now shows the alias, recorded birth date and time, UTC save time and a short revision ID. Opening an older revision keeps it selected for export or deletion. If a second session deletes that revision first, a pending click cannot delete its neighbor.

To repeat the acceptance check, save two fictional charts with the same alias and birth times one minute apart. Reopen the library with its recovery key, open the older revision and check the sidebar against the chart. Edit the draft time and verify the stale-chart warning. Export the saved revision, check its recorded time, delete it, then reopen the newer revision. [Storage and recovery walkthrough](../PRIVATE_STORE.md)

The 500 px layout puts the library behind the sidebar chevron.

## F3 handoff · career rule ledger

The F3 branch starts at accepted F2 commit `66685f3`. It adds the read-only career evidence preview and 11 draft rules. Domain review is pending. The [source inventory and worked examples](../CAREER_LEDGER.md) record the rule locators, scope limits, confidence arithmetic and counterexamples.

## F4 handoff · offline career guide

Branch `feat/career-guide` starts at accepted F3 `307e889`. The deterministic writer, opt-in standard provider adapter, immutable revisions, original PDF and technical annex are ready for private offline testing. The held-out set covers twelve fictional charts and sixty offline or simulated outputs. Live provider quality, human ratings and domain sign-off remain open. [F4 evidence, measured results and example downloads](../CAREER_GUIDE.md)

## F5 handoff · life overview and chart explorer

Branch `feat/life-report-explorer` starts at accepted F4 `95c71c9`. The offline overview includes an executive summary, eight life-domain chapters and a calculated life-course calendar. The explorer groups nine inspection views and supplies divisional charts and period drill-down. Eight original rule proposals await human review. [Feature evidence, reviewer examples and PDFs](../LIFE_OVERVIEW.md)

## F6 handoff · confirmed PDF intake

F5 passed desktop acceptance and fast-forwarded to `main` at `269478f`. F6 starts there on `feat/confirmed-pdf-intake`. The local importer proposes editable natal fields with page and cell provenance. Confirmation goes through the ordinary chart and report path. The handoff includes a fictional upload and the expected results for correction, calculation and cancellation. [PDF walkthrough and limits](../PDF_INTAKE.md)

## F7 handoff · private pilot verification

F6 passed desktop acceptance and merged at `cc34d4a`. On `release/career-pilot`, a clean Python 3.11 install, both browser journeys, PDF reconciliation, erasure during generation and staged recovery passed. The offline pilot is conditional on the human domain and reader gates. The release handoff records the tested commits, remaining owners, replay commands and pass criteria. [Private pilot verification](../PRIVATE_PILOT.md)

## KP add-ons and the next core feature

AstroSage comparison work brought the planned KP track forward. The explorer now covers natal positions, four-level significators and node links, consultation ruling planets, and the career convergence worksheet. The three open cusp sub-sub-lord comparisons still need the astrologer’s reference settings before timing use. F7’s reader and domain acceptance are separate product decisions. [KP comparison and calculation evidence](../KP_CAREER.md) · [Cusp review](../ASTROSAGE_COMPATIBILITY.md#astrologer-cusp-review)

The core strength track resumed with **Kala Bala**. The audited temporal worksheet uses V3.1 §9.1 and includes a comparison against the supplied AstroSage report. **Cheshta Bala** is next, then Drik, aggregate Shadbala, Bhava Bala and Vimshopaka. The separate Sthana, Dig and Naisargika foundation is still in [draft PR 7](https://github.com/WAniruddha/AstAi/pull/7). [Kala Bala evidence and draft review](../KALA_BALA.md) · [Exact strength prompt](feature-prompts.md#specialist-and-subsequent-branches)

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
