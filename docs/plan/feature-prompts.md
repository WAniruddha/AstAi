# Execution prompts

Paste one block per implementation session. Land the planning documents on the agreed integration branch first, or use plan/career-first-release as the integration base for a stacked pilot. Each subsequent feature starts from the accepted predecessor including any fixes. Keep a feature ledger with the actual base SHA, branch, commit, tests, review evidence and remaining limitations. Only an explicitly authorized release step merges or deploys.

## Development workflow

One implementing agent owns each vertical slice across service, UI and tests. A second reviewer can check the diff against the feature contract and an independent verifier can replay fixtures if parallel agent work is authorized. A domain reviewer resolves formula variants and approves interpretive rules; this is a human judgment with a recorded source and decision. The product runtime uses a deterministic workflow with a bounded writer call. It needs no fleet of autonomous model agents.

Use the available Matt Pocock-style skills at specific decision points: **domain-modeling** for chart, fact, technique and verdict terminology; **codebase-design** for the calculation/report interface; **tdd** for the first failing end-to-end example in each feature; **diagnosing-bugs** for reproducible mismatches; **code-review** for standards and spec reviews. Use **grilling** when a genuine product decision needs owner input. Use **no-mistakes** when the owner requests the shipping gate. Do not make network credentials or an installed personal skill a dependency of application CI.

Proposed versioned configuration, introduced by the owning feature only:

| Artifact | Contents, owner and check |
|---|---|
| Repository AGENTS.md | F1 records run/install commands, branch scope, method invariants, fixture policy, format and review expectations. Keep this short and link method docs. |
| pyproject.toml and .github/workflows/ci.yml | Retain Python/package/test authority. Add only exercised dependencies and checks. Keep live paid evaluation separately triggered. |
| config/astai.toml | F2/F4 add typed, validated nonsecret defaults for retention, limits, report profile, provider/model ID, timeout, retries and budget. Fail startup for unknown or inconsistent settings; test defaults and overrides. Read secrets from environment or host secret store. |
| knowledge/rules/ and prompts/ | F3/F4 version rule catalogue, citations, approved examples, output schema, writer template and rejection/repair behavior. Record hashes on each report. |
| Optional repo-scoped agent or skill configuration | Add only when a repeated workflow justifies it. Define a read-only reviewer and test runner with explicit scope. Keep provider credentials, raw PDFs, user profiles and local machine paths out of tracked agent TOML and skill files. |

## F1 · Intake, chart projection and reproducible fixtures

```text
Work in WAniruddha/AstAi. Read docs/plan on plan/career-first-release and find the accepted integration tip before branching.
Implement F1 on feat/chart-evidence-contract from the accepted planning base. Read docs/plan/{README,coverage,design}.md, the V3.1 prompt §§0.3–0.9/E/6/13 and the current models, calculator, input UI and fixture policy. Run the existing suite first. Make the required name/date/time/place flow and city-to-coordinates confirmation work with locked defaults and a manual override. Preserve the existing calculation API and callers. Add a typed versioned snapshot projection with stable fact IDs, method, status, audit and capability omissions. Cover D1 vocation, D10 H1/H6/H10 lords and occupants, D9, applicable raw SAV and as-of MD/AD/PD. Derive sign lords and D10 within-part arc from reviewed sources at unrounded precision. Preserve the existing normalized varga degrees. Keep incompatible frameworks distinct.
Deliver seeded test inputs, independent boundary expectations and concise repo agent instructions. Through the normal UI and API demonstrate one successful calculation, a missing required value, an edited/stale chart and a dasha transition. Check repeatability and the full pytest suite. Report SHA, command results, evidence paths and explicitly unsupported facts; stop at this feature.
```

## F2 · Private storage and report jobs

```text
Work in WAniruddha/AstAi. Read docs/plan on plan/career-first-release and find the accepted integration tip before branching.
Implement F2 on feat/private-report-store from accepted F1. Read docs/plan/design.md, particularly Persistence and memory. Reuse F1 snapshots. Build ephemeral default sessions and explicit local opt-in save/load/delete through the app, using SQLite migrations, owner-scoped immutable chart/report revisions, an idempotent job table and transactional cleanup. Make the existing Streamlit cache safe for two unrelated sessions. Define a typed application service for creating, claiming, completing and expiring a job. Persist safe metadata and hashes; include as-of instant, input revision and engine/rule/model/template versions in cache decisions. Implement config defaults, expiration and restart behavior. Generate exports from owned records. Write no personally identifying details to logs.
Test migration from an empty/previous database as applicable, duplicate submit, crash and lease reclaim, stale/repeated completion, late completion after deletion, restore cleanup and two-owner isolation. Exercise save/reopen/delete from the UI, run pytest and report tested retention behavior and the private-pilot deployment boundary. Stop at this feature.
```

## F3 · Career evidence and authored rules

```text
Work in WAniruddha/AstAi. Read docs/plan on plan/career-first-release and find the accepted integration tip before branching.
Implement F3 on feat/career-rule-ledger from accepted F2. Read docs/plan/design.md and V3.1 §§0.4, 6, 17.1, 18. Implement a deterministic rule catalogue and EvidencePacket builder for D1 H10/lord, D10 H1/H6/H10, D9 and relevant SAV corroboration. For each released rule supply source and locator, school/tier, required fact IDs, predicate, interpretation limits, technique family, direction, counterevidence and revision. Classify unresolved source variants explicitly. Keep unreviewed rules in draft mode until the domain reviewer approves them. Implement the prompt's exact independent-technique confidence calculation, mixed verdict and T3 default. Exclude omitted facts. Output a coverage and omission list for each packet.
Expose a read-only career evidence preview for a selected chart. Build synthetic worked examples showing agreement, tension and insufficient evidence, plus counterexamples for each rule; independently compute expected verdicts. Run unit, integration and full baseline tests. Report source inventory, rule sign-off status, observed outputs and missing coverage. Stop at this feature.
```

## F4 · Career guide, writer evaluation and delivery

```text
Work in WAniruddha/AstAi. Read docs/plan on plan/career-first-release and find the accepted integration tip before branching.
Implement F4 on feat/career-guide from accepted F3. Read docs/plan/design.md, research.md and the 14-page reference for audit layout. Build Career guide from an approved EvidencePacket through a deterministic writer, a provider adapter, a versioned ReportDraft schema, validation and immutable ReportRevision. Implement the proposed writer instruction. Give users a detailed vocational synthesis, work environments, plausible role families with evidence and tradeoffs, conflicting signals, calculated period context and practical experiments. Render factual clauses and dates from the snapshot. Show coverage, uncertainty and evidence links. Make an original downloadable PDF plus a technical annex from the same revision. Preserve the charts across generation failures.
Add a standard Z.ai API adapter behind configuration and opt-in, with redaction, token/time/cost bounds, one repair, and deterministic fallback. Enforce chart ownership, matched rule predicates and allowed meanings. Use synthetic data and a mocked endpoint for CI. Run the blinded evaluation and release criteria in design.md. When a standard API credential and spending authorization are available, compare both GLM candidates against the offline baseline on the identical held-out packets and record actual cost/latency and reviewer ratings. Otherwise deliver offline and label provider quality unevaluated. Test a plausible but false claim using valid IDs, transport errors, malformed JSON, unsupported dates, duplicate jobs and reopening/export. Report mode, evidence and examples. Stop at this feature.
```

## F5 · Life overview and chart explorer

```text
Work in WAniruddha/AstAi. Read docs/plan on plan/career-first-release and find the accepted integration tip before branching.
Implement F5 on feat/life-report-explorer from accepted F4. Read docs/plan/coverage.md and design.md; inspect both reference PDFs. Build three destinations for the selected chart: career, life overview and charts/periods. Write an original general report with an executive overview, distinct life-domain chapters and life-course period context through later life, using approved rule evidence and clear section-level omissions. Reuse the writer/validator and export contract where applicable. Add original domain-specific rules with review and counterexamples before showing interpretations. A thin paragraph repeated across chapters fails acceptance. Cover identity, learning, work, relationships/home, resources, wellbeing and later-life themes without predicting death or making medical claims.
Preserve the nine existing inspection views. Group them, add a varga selector with legible chart and table equivalents, and support Vimshottari period drill-down with date/method labels. Advertise only enabled systems. Show calculation and report revision together. Verify all 16 vargas and empty/partial capabilities, visually inspect long PDF tables and diagrams, exercise keyboard navigation, and check that switching charts cannot retain the previous reading. Run full tests and report chapter coverage and original-source status. Stop at this feature.
```

## F6 · Optional birth-data PDF intake

```text
Work in WAniruddha/AstAi. Read docs/plan on plan/career-first-release and find the accepted integration tip before branching.
Implement F6 on feat/confirmed-pdf-intake from accepted F5. Read design.md and coverage.md; inspect the natal details panel and competing annual/KP panels in the 56-page sample. Add local bounded PDF parsing for that text template. Map natal name/date/time/place and optional coordinates/zone, preserving original label, snippet and page; associate column headings with their values. Treat document contents as untrusted data. Require user confirmation and allow field-level correction, missing-value entry or manual start. Recompute through F1 after confirmation, distinguish source settings from selected settings, and purge temporary material. Keep source documents and their prose out of retrieval and model calls.
Generate fictional PDFs with reordered columns, DMS, competing dates, scans, bad files, missing values and ambiguous places. Check file size/page/time limits. Compare confirmed import with equivalent manual entry down to computed values and reports with pinned versions. Demonstrate correction, rejection and cleanup. Report supported layouts and failure behavior. Run full suite. Stop at this feature.
```

## F7 · Release verification and operational handoff

```text
Work in WAniruddha/AstAi. Read docs/plan on plan/career-first-release and find the accepted integration tip before branching.
Implement F7 on release/career-pilot from accepted F6, or the last accepted pilot slice identified by the owner. Read the entire docs/plan directory. Reproduce a clean Python 3.11 install and run existing tests, independent reference checks, seeded boundaries, held-out writer evaluations and fresh-session browser/UI smoke. Demonstrate intake → chart → career PDF and annex → life report → charts → save/reload/delete; repeat on the supported PDF path if included. Verify that UI facts agree with exported facts; test strict ephemeris failure, provider timeout/rate limit, sensitive field redaction, backup/restore expiry, two-session isolation and deletion during generation.
Review with the domain reviewer and a product reader. Produce a requirement-to-evidence table including commit, method, fixture, test command, result and reviewer; give failures an owner and release consequence. Record rights review, actual model/cost/latency, supported capabilities, configuration and restore/rollback commands. Fix within-release regressions and repeat affected gates. A private pilot can run offline; label untested live features. Shared deployment requires the identity, rights, persistence and privacy gates in design.md. Return ready/conditional/blocked status and outstanding items; await separate authorization to publish or deploy.
```

## KP ruling planets

```text
Work in WAniruddha/AstAi. Start feat/kp-ruling-planets from the accepted main containing the four-level significator worksheet. Record the base SHA and run the baseline suite. Read Kundali Master Prompt V3.1 §§1.1, E.1–E.4 and 15.2, docs/KP_SIGNIFICATORS.md and the KP compatibility notes.

Add a consultation time and place to the KP explorer. Offer the current instant and the selected chart’s birthplace as editable defaults. Show the effective local time, time zone and coordinates. For that consultation, calculate the sunrise-based day lord, the sign and star lords of the Lagna, and the sign and star lords of the Moon. Preserve all five role labels when a planet occurs twice. The Lagna and Moon sub-lords are optional. Show how Rahu or Ketu represents a ruling planet using the documented node links for the consultation chart.

Use the Swiss Krishnamurti convention in §E.1 for the V3.1 result and label the ayanamsa and backend. The existing KP New position and significator worksheets have their own reference convention. Expose the consultation result through the API and explorer. Reconcile each role with an independent fixture using matching settings. Test the local sunrise boundary, a changed location, an edited consultation time, and replay of the original natal chart. Run the full suite and stop at the verified worksheet. Career convergence and event timing are later slices.
```

## KP career convergence

```text
Start feat/kp-career-convergence from the accepted ruling-planets merge. Read V3.1 §§13.1, 15.2, 15.7–15.8, 18.3 and K12. Use the selected natal chart and a separately pinned consultation. Show the career/service cusps and their sub-lords’ natal four-level house significations. Compare running Vimshottari MD/AD/PD lords at the consultation instant with those natal houses, the five consultation ruling roles and the node representatives. Identify both favourable (2,6,10,11) and negating (1,5,9) houses, preserving mixed evidence. Label any §15.8 net as a T3 adjunct. Show the period methods, time bounds and sources. Report unsupported inputs or uncovered dates explicitly. A consultation match has Low weight. Follow §18.3 before publishing any event window.
Expose the same technical worksheet through the API, explorer and downloads. Replay a fictional case with independently determined cusp sub-lords, period lords and ruling-planet matches. Test changed dates, period boundaries and saved-chart isolation. Run the full suite. The core strength track and pilot acceptance have their own handoffs.
```

## Specialist and subsequent branches

Run these after the pilot or on a separately resourced track. Each prompt targets one independently releasable feature. When a family needs multiple methods, repeat its prompt for one named method per branch. Keep the integration sequence calculation → independent verification → explorer → eligible report evidence.

```text
Work in WAniruddha/AstAi. Read docs/plan on plan/career-first-release and find the accepted integration tip before branching.
Build the next strength slice on feat/strength-<component> from the accepted integration tip. Review PR 7 against current main, including complete Sthana, Dig and Naisargika; preserve its draft owner's review state. Choose the next missing component in order Kala, Cheshta, Drik, aggregate Shadbala, Bhava Bala, Vimshopaka. State the chosen convention, sources and dependencies in a method doc. Implement only that component through ChartResponse, audit and explorer; add independent values, units, boundary cases and alternating-profile/concurrency tests. Release downstream rules only for approved measures; total and threshold ratios require all components. Run pytest and return compatibility, test evidence and the next component.
```

```text
Work in WAniruddha/AstAi. Read docs/plan on plan/career-first-release and find the accepted integration tip before branching.
Build KP on feat/kp-<slice> from the accepted integration tip. Begin with a named Krishnamurti ayanamsa and separate Placidus planet/cusp sign/star/sub/sub-sub table. Next slices are four-level significators and node rules, then ruling planets at analysis location/time, then career convergence. Freeze one slice per branch, document the school and boundary conventions and verify against independently sourced KP fixtures with matching settings. Test exact/near subdivisions, wraparound, missing coordinates and alternating Lahiri/KP concurrent calculations. Preserve Parashari results. Expose method-labeled tables and enable reports only for verified fields with reviewed rules. Run pytest and compare reference discrepancies before declaring readiness.
```

```text
Work in WAniruddha/AstAi. Read docs/plan on plan/career-first-release and find the accepted integration tip before branching.
Build one new method from docs/plan/coverage.md on feat/method-<name>. In dependency order take Jaimini Karakas and Arudha, then Chara Dasha; Yogini is independent. Transits and Sade Sati need a pinned analysis epoch; Varshaphal needs its own return chart. Special lagnas, yoga/dosha and upagrahas each need their own convention. Declare exact inputs, independent reference, half-open intervals where applicable, sensitivity, source rights and capability gate. Implement a typed calculator, reference and boundary tests, explorer view and evidence projection for this one method. Compare compatible source tables, document discrepancies, run full tests and return demonstrated coverage. Keep timing conclusions behind the V3.1 convergence gate.
```

```text
Work in WAniruddha/AstAi. Read docs/plan on plan/career-first-release and find the accepted integration tip before branching.
Extend one approved product domain on feat/domain-<name> from the accepted release. Select the requested domain (relationship, finances or health), gather only its expressly optional user context and reuse the shared fact/rule/report contract. Agree on scope and responsible wording for that domain. Build licensed/original source coverage, held-out cases with conflicting evidence, a dedicated tab, export and deletion coverage. Run the same grounding, privacy and human-fit gates as career, with domain-specific reviewer sign-off. Report tests and limitations and stop after that domain.
```

```text
Work in WAniruddha/AstAi. Read docs/plan on plan/career-first-release and find the accepted integration tip before branching.
Prepare shared hosting on feat/multi-user-storage from the accepted private release. Implement authentication and owner-scoped access on every read, write, artifact and job. Migrate the run store and private objects with a reversible rehearsal. Document retention, encrypted backup/restore, account erasure, budgets, incident owner, wrapper/ephemeris licensing and provider data terms. Rehearse tenant isolation, deletion and rollback on synthetic accounts. Submit readiness evidence without deploying.
```

```text
Work in WAniruddha/AstAi. Read docs/plan on plan/career-first-release and find the accepted integration tip before branching.
Add an optional report Q&A tab on feat/report-questions only after shared identity and approved report revisions exist. Bind every turn to one owner, thread, chart and selected report. Retrieve only allowed facts and cited rules; use an explicit opt-in for durable conversation memory with inspection and deletion. Return evidence links and acknowledge missing support; recompute through the engine when inputs change. Test cross-chart leakage, stale revisions, forgetting, unsupported questions and provider outage. Keep manual and PDF intake and stand-alone reports fully operable. Return evaluation results and stop at this feature.
```
