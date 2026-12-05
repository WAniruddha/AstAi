# Life overview and chart explorer

F5 starts at accepted F4 commit `95c71c95bf0a415a9dd7e1c3cbf5b2ca81ab1e4f`. The three destinations use the same confirmed chart and analysis instant. To try them, calculate a fictional chart, open **Life overview**, and choose **Generate life overview**. Expand a chapter, inspect its evidence, then prepare its two PDFs. The guide includes its technical annex. The standalone annex carries the same report and calculation IDs. Save on this device to reopen either report via the private library.

## What the report contains

Page 1 of the fictional Pune report pairs the D1 birth chart with the D9 Navamsha. On page 2, **Work and contribution** puts D10 beside the question of which responsibilities to take on. Follow the Sun from the natal tenth-house record to its position in D10, then try the handoff exercise before committing to a larger responsibility. The chapter states when a role decision should stay open. [Life overview](examples/life-overview.pdf) · [Technical annex](examples/life-annex.pdf)

The executive overview brings together the first and tenth houses, the running MD/AD/PD where available, and chapter coverage. Each chapter includes its own question, a cited natal house and its lord’s placement where available, and a practical exercise. Learning also inspects D24, work D10, relationships D9, home D4 and resources D2. These are identified as separate Whole Sign frameworks. The original D1 occupancy rules use the natal record alone. Additional divisional facts provide inspection context.

The life-course calendar shows birth, the pinned instant, and illustrative anniversaries at 18, 40, 65 and 80, ordered by date. February 29 uses February 28 in a non-leap anniversary year. The major period and its original boundaries come from the stored calculation. The lookup ends at the published horizon even when the last generated interval ends later. A missing major period or subperiod is identified by its uncovered dates. When a subperiod is missing at the pinned instant, the explorer leaves that selector empty and permits browsing its siblings. The age checkpoints are occasions for reflection and make no assumptions about milestones, health or lifespan.

## Original rules and reviewer worksheet

All eight interpretations and all chapter prose were authored for AstAI. The repository’s K1 Whole Sign rulership and the calculated natal house row supply each rule’s inputs. The rule catalogue labels house occupancy as the technique and assigns neutral direction. Its readings are original editorial proposals with an unclassified doctrine tier. **All eight rules await human domain sign-off.** Readers currently see calculated facts, standalone reflection exercises and a chapter-specific omission. A reviewed rule must also match the selected chart. No medical, financial or event prediction is released.

The following are zero-based indices in `tests/synthetic/chart_inputs.py`, seed 505. The counterexample for each rule is chart 0. Inspect `/whole_sign_houses` for the cited house in both charts. Test-only approvals exercise both sides and expire when the signed rule digest changes. A production reviewer must examine the precise reading and its limit in `src/astai/life_rules.py`, check both examples, and supply their identity, decision record and matching digest. The digest binds the predicate convention, authored wording, limit, revision and examples.

| Chapter | Proposed predicate | Matching case | Counterexample in chart 0 | Reflection without sign-off |
|---|---|---|---|---|
| Identity | Sun in H1 | 19, Capricorn | H1 Pisces, empty | Compare two accounts of a decision |
| Learning | Mercury in H5 | 15, Cancer | H5 Cancer, empty | Teach an idea and test transfer |
| Work | Saturn in H10 | 2, Pisces | H10 Sagittarius, Saturn absent | Ask the next user about a handoff |
| Close relationships | Venus in H7 | 2, Sagittarius | H7 Virgo, empty | Compare two accounts of reciprocity |
| Home | Moon in H4 | 3, Cancer | H4 Gemini, Ketu only | Test one small change to a shared space |
| Resources | Jupiter in H2 | 33, Capricorn | H2 Aries, empty | Inventory available time, tools and commitments |
| Everyday wellbeing | Moon in H6 | 10, Virgo | H6 Leo, empty | Simplify an ordinary transition |
| Later-life interests | Jupiter in H9 | 10, Sagittarius | H9 Scorpio, Mars only | Preserve one skill or story for another person |

The 14-page stage reference informed the ordering of methods, evidence, charts and date boundaries. The 56-page reference informed chapter navigation and the pairing of divisional diagrams with tables. The published report and annex use the fictional Pune chart and AstAI’s own readings. A separate import check uses the AstroSage sample to verify its birth details and KP worksheet. [Fictional example report](examples/life-overview.pdf) · [Same revision’s annex](examples/life-annex.pdf)

## Explorer and verification

**Charts and periods** groups up to ten views under natal charts, KP system, divisions and strength, calendar and periods, and audit. **KP system → KP positions** shows the Placidus cusp and planetary lord tables. New life overviews include them in both annex formats. The enabled-systems table reflects the selected calculation. The varga selector offers the supplied members of D1, D2, D3, D4, D7, D9, D10, D12, D16, D20, D24, D27, D30, D40, D45 and D60. Each North Indian diamond diagram fixes the houses and numbers the signs. A twelve-house text table accompanies the original placement table with degrees, amsa and boundary distances. The D7 profile and D60 precision warning follow the calculation. The UI serves diagram and PDF bytes within the session.

In **Calendar and periods → Vimshottari**, choose the major period, subperiod and sub-subperiod. Dates, UTC offsets, method, year basis and exclusive-end convention are explicit. The explorer filters by both parent path and interval. For example, synthetic chart 0 has two Mars major periods more than a century apart; selecting the later one exposes only its own children. The annex prints the MD/AD register with repeated column headers. The interactive view also supports PD and retains the separate five-level birth path.

The offline API accepts the existing snapshot request at `POST /v1/life/overview`. Saved charts support `POST /v1/library/{run}/life-overview` with an optional regeneration UUID and `GET /v1/library/{run}/life-overview/{report_id}?format=json|pdf|annex`. Saved routes require the owner’s bearer key. Different chart, report kind and owner combinations cannot reopen a revision. Repeated jobs reuse the same result. Saving an existing session revision verifies its content against the owned snapshot.

Use `python -m pytest -q tests/test_life_overview.py` for the feature and `python -m pytest -q` for the full suite. The F4 baseline passed 167 tests. F5 coverage includes all chart/table pairs, the existing independent varga reference fixtures and profile differences, positive and negative rule examples, empty and partial capabilities, the lookup horizon, two-chart switching, save/reopen/delete, both PDF formats and ownership. The full local suite passed 186 tests, including 19 F5 cases. Firefox keyboard checks exercised all three destinations, overview generation, D9 to D60 selection and the three period selectors. The historical F5 Moshier example had 21 evidence entries, 10 major periods, 82 subperiods and 16 diagram/table pairs. Its age-80 checkpoint fell on 16 January 2053 in the recorded Ketu major period. Visual inspection covered the repeated calendar headers on page 8 of the 26-page report and the D60 diagram and house table on page 22 of the standalone annex. Specialist systems and PDF intake remain outside this feature.
