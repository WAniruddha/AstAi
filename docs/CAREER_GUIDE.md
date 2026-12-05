# Career guide · F4 private pilot

The offline guide and its PDF exports run on the accepted F3 integration commit `307e889d014c4f232d4eef9ec83e9be37fbf7025` plus the changes on `feat/career-guide`. The production catalogue has eleven draft rules and zero human approvals. Current guides can describe calculated placements and period boundaries, compare work environments, and suggest work samples. The application withholds chart-specific career interpretations until an approved predicate matches. Occupational mappings and predictive windows have their own omission entries.

## Try one revision

1. Open the AstAI visual test shortcut or start `streamlit run streamlit_app.py`. Enter fictional birth details and calculate. Choose **Career guide** and **Generate career guide**. The default writer runs locally.
2. Read **Should I change roles?** beside the D10 career chart. Find the same planet in the D1 birth chart and D9 above it. Each North Indian diamond fixes house 1 at the top. Count houses anticlockwise. Numerals identify signs. Follow the D1.H10 link for the tenth house, its ruler and occupants. The annex supplies all twelve house rows, calculation methods and source pointers.
3. Check the three active periods against **Career evidence** at the displayed analysis instant. An instant belongs to a period from its start up to its exclusive end. When an audited chain is unavailable, all three dates are withheld. Return to the guide after changing the instant and generate a revision for that instant.
4. Look for the tradeoffs and try the work samples. A coordinator can test a handoff by asking someone to act on it. An analyst can test a brief by asking which decision it informs. In the released catalogue the two options are unranked.
5. Select **Prepare PDF downloads**. The first link delivers the guide with its annex. The second delivers just the annex. Compare the revision ID, analysis instant, periods and evidence in both. The privately delivered files open offline.
6. Choose **Generate another career guide revision**, then switch back to the earlier revision in the picker. **Save on this device** persists the chart and the session guides for that instant. Reopen the saved library with the recovery key and select **Open saved chart**. Reopening and exporting use stored content. For a guide generated before saving, the saved export adds the library’s chart save timestamp to the annex, and the JSON endpoint supplies it in the X-AstAI-Chart-Saved-At header. The original revision body keeps its generation-time metadata. Deleting the saved chart removes its guides.

### Downloadable worked example

The fictional Pune example uses the offline writer and the production approval register. Its natal tenth house is in Leo. Follow its ruler, the Sun, from Aquarius in D1 house 4 to Aquarius in D9 house 8 and Cancer in D10 house 1. At 1 December 2026, 00:00 UTC, the calculated major period, subperiod and sub-subperiod are Sun, Rahu and Jupiter. The opening explains why the role decision is open and gives the reader a question to ask each hiring manager. [Career guide](examples/career-guide.pdf) · [Technical annex](examples/career-annex.pdf)

Zero independently counted techniques gives “Insufficient reviewed evidence for a career direction.” A genuine conflict between reviewed indicators is labelled “Mixed indications.” The review worksheet shows the proposed readings and actions for agreement, tension and insufficient evidence alongside what the pilot currently releases. The structured calculation, evidence references, methods and rule decisions remain available for future retrieval. [Worked cases](examples/chart-first-review.txt)

The 14-page S0–S4 reference informed the audit sequence, with method and configuration, calculated values, period boundaries and explicit omissions. The narrative, typography, pagination and examples are original. No reference subject's birth details or text are used in generation or CI.

## Writer and privacy

Both entry points project the calculation through the released F3 packet builder with T3 disabled. Each draft has seven ordered sections. Each admissible section binds its meaning, limitation, exercise, matched rule IDs and allowed facts. A provider may select phrasing and exercises from that set. The validator compares whole sections. A valid ID attached to a false conclusion fails validation. The renderer takes the actual values and period dates from the snapshot. An immutable report carries the snapshot and rule-pack identities, versions, instruction hash, method, provenance, writer, usage and result.

`POST /v1/career/guide` calculates a session-only offline guide from a `SnapshotRequest`. For a saved chart, `POST /v1/library/{run}/career-guide` accepts `provider_opt_in` and an optional UUID `generation_id`. Retrying the same request reuses the job. Use another UUID for intentional regeneration. An active identical job returns HTTP 409. Read a saved revision with `GET /v1/library/{run}/career-guide/{report_id}` and choose `format=json`, `pdf` or `annex`. Library routes require the owner's bearer key. Reports belong to a specific run, including when two owners saved the same calculation.

The standard Z.ai adapter is disabled in the shipped `config/astai.toml`. A pilot operator with spending authorization can set `[writer].enabled = true`, select `glm-5.3-flash` or `glm-5.3`, and supply a standard `ZAI_API_KEY` to the backend. The user must also opt in for that generation. Each new guide starts with its provider consent box cleared. The adapter sends only controlled options and symbolic references. It excludes names, places, coordinates, raw birth inputs, calculated dates, keys for the private library and report/snapshot identities. It uses the standard endpoint with redirects disabled. [Standard API](https://docs.z.ai/api-reference/llm/chat-completion) · [Pricing](https://docs.z.ai/guides/overview/pricing)

The defaults allow 45 seconds total, at most two calls including one repair or rate-limit retry, a conservative 18,000-token input bound, at most 3,500 output tokens per call, a 96,000-byte response limit and at most USD 0.10 for the entire job. Before each call the adapter reserves the maximum estimated charge. Missing usage retains a separate upper bound. A reclaimed paid job completes offline and flags its earlier charge as unconfirmed. A failure keeps both the chart and earlier reports available.

## Blinded evaluation and release decision

Run the offline replay from the repository root with the development dependencies installed.

```sh
python -m pytest -q
python evaluation/career_guide.py --output /tmp/astai-f4-review
```

The held-out manifest in the runner uses seed 40261, distinct from F3 authoring seed 1701. Twelve fictional Moshier charts cover agreement, tension, partial capabilities and sparse evidence. Four T2 approvals exist only within the evaluation process. Optional audit failures are applied before snapshot projection. Each chart gets one offline guide and two mocked runs for each GLM candidate. An independent oracle reads the underlying chart tables and dasha paths, derives the votes and compares every admitted fact value, matched rule, direction, confidence and period across the 60 anonymized outputs.

| Held-out case | Independent expectation | Observed in the synthetic approval fixture |
|---|---|---|
| 21 | Natal direct plus D10 exaltation, two independent supporting techniques | Supporting, Medium |
| 49 | Natal direct and D9 repetition share the natal measurement | Supporting, Low |
| 39 | D9 sign repetition and D10 debilitation, one vote each | Mixed, Low |
| 2 | Natal direct, period gate withheld | Supporting, Low, no period dates |
| 4 | Divisional evidence withheld and zero matched findings | Mixed, Low, no vocational conclusion |

The recorded offline run had zero oracle discrepancies. Guide generation took 1/2 ms at p50/p95 offline (12 runs), 2/3 ms for mock Flash and 2/3 ms for mock GLM-5.3 (24 runs each). Each mock candidate returned 28,800 input and 21,600 output tokens across its 24 runs, with zero retries in this comparison. These are fixture usage values and local adapter timings. Actual provider spend was USD 0. The test suite separately exercises malformed JSON, false prose with valid IDs, untrue predicates, unsupported dates, refusals, rate limits, transport errors, deadlines, repair and deterministic fallback.

For the human evaluation, give reviewers only `blind/` and `ratings.csv`; keep `adjudication-key.json` with the coordinator until ratings are frozen. A domain reviewer checks source fidelity, omitted counterevidence and methodology for each code. A product reader independently rates clarity, specificity, practical value and uncertainty from 1 (unusable) to 5 (excellent), with a written reason and any critical error. Calculate medians per dimension and candidate after unblinding. A pass requires medians of at least 4, zero critical factual errors, a p95 at most 90 seconds and at most USD 0.10 per accepted guide. Each output includes the limitations and evidence for the reviewer to inspect.

The accepted base passed 141 tests. The F4 suite passed 167 tests locally, including the Streamlit entry point, FastAPI ownership checks, the 100-case calculation baseline and the held-out replay. A headless Firefox smoke opened a private fictional chart, activated generation by keyboard and exposed both PDF downloads. PDF text extraction checked IDs and dates, and rendered pages were inspected for pagination and legibility.

**Release status.** Offline engineering and automatic factual checks passed. Human source sign-off and reader ratings are pending. Both live GLM candidates have **unevaluated quality, live latency and actual per-guide cost**. No standard credential and spending authorization were available together. A separately authorized operator can run the same blinded comparison with `--authorize-live-spend` and an enabled standard API credential. That run allows up to 48 paid jobs with a combined ceiling of USD 4.80. Its key records per-run elapsed time, usage and accepted or fallback status. A candidate requires all 24 accepted provider drafts for a complete live comparison. Fallback guides are shown separately. Retain the observations, reconcile actual charges against provider billing and collect reviewer scores before promoting a model. The pilot supplies period context and practical comparisons. Sector-specific suitability, cancellation and predictive windows await separately reviewed evidence.
