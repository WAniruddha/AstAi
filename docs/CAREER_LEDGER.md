# Career evidence preview (F3)

F3 starts at the accepted F2 commit `66685f3`. The preview asks one question for one confirmed chart and analysis instant. Which independent techniques support or strain the natal tenth-house career indication? The rule catalogue contains 11 draft rules. Domain sign-offs recorded at handoff are **0 of 11**.

## Read a packet

Open **Career evidence → Career rule ledger** after calculating or reopening a saved chart. The default view applies approved rules only. **Inspect draft rules** opens a labeled domain-review view. **Include experimental rules (T3)** also evaluates eligible T3 rules. The rule coverage panel contains the exact fact IDs, sources, scope limits, missing dependencies and individual predicate outcomes. Selecting a different saved revision takes effect when you open that chart.

`POST /v1/career/evidence` accepts the [F1 snapshot request](CHART_EVIDENCE.md) and returns a released packet. The optional query parameter `include_experimental=true` still requires approval. The UI and API use the same builder. Previewing has no persistence side effects. The packet contains a revision hash, UTC instant, locale, catalogue hash and the relevant chart facts with F1 source pointers. Birth input and recovery credentials stay outside this contract.

## Source inventory and sign-off

The interpretive specification is the [repository edition of the Kundali Master Prompt V3.1](../AC%20%20%20Z%2B%20%20%20V3.1%20%20%20Kundali%20Master%20Prompt%20V3.1%20%20%20261115%20%20%2011.md). F1 supplies the computational facts. The [feature design](plan/design.md) supplies the packet and approval requirements. The wording, joins and scope limits in the [catalogue](../src/astai/career_rules.py) are original pilot implementations. The sample PDFs supply no interpretive authority. A classical translation, passage rights and independent doctrinal sign-off have yet to be verified.

| Draft rules | Source and locator | Convention and review boundary |
| --- | --- | --- |
| Natal tenth lord in its own house (1) | §§6.3, 17.1 and 17.4 | T2 pilot reading of direct emphasis. Uses Whole Sign and K1 single rulership. Chalit and the node co-lordship variant remain separate. |
| Natal tenth lord exalted or debilitated in D10 (2) | §6.3, E.5, K3 | T2. Join the natal lord to its D10 sign. The seven-graha table excludes disputed node dignities. D1 Moolatrikona degree variants and cancellation factors are outside this predicate. |
| Natal tenth lord repeats its sign in D9 (1) | E.5 VG row, §§5.3(2), 6.3 and 18.1 | D9 sign repetition has T1 status in the prompt. Its use as career corroboration is a narrower T2 draft. House repetition (BG) and element repetition (TG) are separate variants. |
| Natal tenth lord rules or occupies D10 H1, H6 or H10 (3) | §§6.2–6.3 for the key houses and cross-check | The directional link is original and its independent source is unverified. These T3 readings describe self-drive, daily work and authority respectively. |
| Raw SAV in the natal tenth-house sign (4) | §10.2 bands and §17.8 house-sign cross-check | T3 author-defined bands of ≤22, 23–25, 26–29 and ≥30. Match the D1 sign to audited, unreduced SAV. Each band is display-only when enabled. |

The catalogue records source, locator, school, tier, direction, required fact templates, predicate, counterevidence, limit and revision. At evaluation, `{lord}` and `{sign}` resolve from `D1.H10`. The packet keeps the concrete evidence and each counted vote's rule IDs. Missing or omitted facts exclude dependent findings. An empty house and a raw SAV of zero are valid values.

A domain reviewer needs to examine the named source and its permitted use, the positive and negative cases, and the proposed reading and limits. Record the reviewer and decision reference in `APPROVALS` for the exact rule digest. Rule wording, tier, predicate parameters, revision, method version and K3 table are bound by the digest. Update the method version when predicate semantics change. A changed digest returns the rule to draft until reviewed again. Source disagreement and a test passing are recorded separately from approval.

## Independent-technique scoring

The [ledger](../src/astai/career_ledger.py) implements V3.1 §§0.4, 17.1 and 18.2. Each T1/T2 technique contributes once. Readings of the same measurement across technique families also contribute once. The house used to select which lord or sign to inspect identifies the subject. The measurements are the resulting placement or SAV fact IDs. A qualified direction such as a mitigated minus counts as zero. T3 contributes zero **votes**, including when visible.

The prompt requires independence and leaves internal conflicts within a technique unspecified. The pilot convention merges connected readings that share a family or measurement. If their effective directions differ, the group contributes one mixed entry. Its member rule IDs stay visible. A majority of positive or negative votes sets the direction. A tie gives mixed/Low. For a tie the packet displays the two equal directional counts as ag and op. An empty ledger is a zero-count tie with an explicit insufficient-evidence rationale.

For a directional verdict, let Q = op + mx/2. High requires ag ≥ 4 and Q ≤ 1. Otherwise Medium requires ag ≥ 4 and Q ≤ 3.5, or ag of 2–3 and Q ≤ 2.5. All other cases are Low. Birth-time uncertainty does not alter this arithmetic. The available T1/T2 families in this draft pack cannot produce High on a chart. Boundary tests exercise it using independent synthetic technique entries.

## Worked review examples

[Fixed fictional requests and expected results](../tests/synthetic/career_worked_examples.json) use the seeded F1 generator, the local Moshier calculation and an analysis instant of 1 December 2026 at 00:00 UTC. The expected votes below are hand-counted from the F1 placements and §0.4. The comparison uses draft review, with T3 off.

| Case | Independent reading | Expected verdict |
| --- | --- | --- |
| Agreement · Fictional 089 | Cancer H10, its lord Moon in natal H10 gives one distance-axis support. Moon in Taurus in D10 gives one dignity support under K3. D9 Virgo supplies no repetition. | 2 supporting, 0 opposing, Q = 0 → **+ / Medium** |
| Tension · Fictional 383 | Taurus H10, its lord Venus repeats Sagittarius in D1 and D9, giving one varga support. Venus in Virgo in D10 gives one dignity strain. | 1 supporting, 1 opposing, Q = 1 → **mixed / Low** |
| Insufficient · Fictional 002 | Virgo H10, Mercury in natal H2, Capricorn in D1, Virgo in D9 and Gemini in D10. Neither a direct placement, sign repetition nor exceptional D10 dignity matches. The 33 raw SAV points add a display-only strong band when T3 is enabled. | 0 countable entries, Q = 0 → **mixed / Low, insufficient** |

[Rule and confidence tests](../tests/test_career_ledger.py) name a positive example and counterexample for every rule and cover opposite directions, overlapping inputs, quorum thresholds, missing methods and approval changes. [Integration tests](../tests/test_career_preview.py) go through FastAPI and the Streamlit calculator, including a saved-chart switch. Run both files with `python -m pytest -q tests/test_career_ledger.py tests/test_career_preview.py` and the full suite with `python -m pytest -q`.

Coverage ends at this career subset. The preview does not supply role recommendations, predictive windows, D10 Dikpala, KP or Jaimini readings, aggregate strength, Chalit reconciliation or a generated career guide. The packet preserves the F1 omission reasons and IDs of unused available facts. Running MD/AD/PD remain context. Missing aspect and cancellation predicates limit what can be concluded about any apparent strain.
