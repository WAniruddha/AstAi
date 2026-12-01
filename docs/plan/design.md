# Product and technical design

## User journey

1. Start a chart using name, local DOB, time of birth and named birthplace. Keep the current India resolver and its locked latitude/longitude; an explicit switch enables exact coordinates. Echo place, time zone, coordinates and precision before calculation. Retain ambiguity and source. Permit a display alias for the private pilot. Leave employment, relationship and goals off the intake form.
2. Alternatively choose **Import birth details**. Support the supplied text-based AstroSage natal panel first. Show candidate value, original snippet, page, confidence reason and conflicts. Accept edits to individual fields and ask only for missing mandatory values. A confirmed import enters the identical calculation path. If only chart tables survive, offer a sourced read-only preview or manual completion. Never silently infer birth time from a chart, default missing minutes, or apply a current UTC offset to a historical date.
3. Present three destinations on the same chart revision. **Career guide** opens with a readable conclusion and expands into themes, alternative roles, evidence, tensions, timing context and practical experiments. **Life overview** covers identity, learning, work, close relationships, home, resources, wellbeing, later-life interests and reflection across a life course. Use independently authored chapters and computed period context where available. Avoid invented milestones, diagnoses, death dates or lifespan estimates. **Charts and periods** groups the nine existing views, all 16 vargas, period drill-down, methodologies and audit. Show a capabilities table for planned systems.
4. Review, export, regenerate or erase. Show saved chart date, pinned analysis instant, revision and limitations on every output. Changing time or place marks existing results stale. Regeneration produces a new revision and keeps the previous guide identifiable until deletion.

## Data flow and ownership

Keep the Python modular monolith. Both the Streamlit action and FastAPI route call the same application services. Preserve the existing /v1/chart/calculate wire format and failure semantics. No network is needed between this UI and its in-process services.

    confirmed BirthData → calculate_chart → ChartResponse + audit
      → capability checks → versioned ChartSnapshot → fact projections
      → approved rules with satisfied predicates → EvidencePacket
      → section outline → writer → claim validator → ReportRevision
      → reader views + downloadable report + technical annex

| Contract | Required content and ownership |
|---|---|
| ChartSnapshot | Internal chart ID, schema version, canonical calculation inputs, calculation fingerprint, engine version, actual ephemeris backend/data identity, time zone, method profile, audit flags. Calculation owns values. Pilot may use labeled Moshier locally. Strict Swiss mode must fail clearly if data is missing. |
| Fact | Stable key, typed value, units, source path in snapshot, framework, convention, status [C/U/K/A/O], gate result. Derive sign lords, D10 part arc and occupations with recorded formulas. Distinguish omitted, approximate and zero. |
| Rule | ID/revision, domain, named tradition, original licensed source/locator, doctrine tier, required capabilities, predicate, conclusion family, direction, contraindications and technique family. Domain reviewer approves positives, counterexamples and wording. |
| EvidencePacket | Snapshot ID, as-of instant, locale, rule-pack hash, fact IDs, applied rule IDs, agreements/conflicts, missing dependencies, confidence rationale. Keep chart facts separate from practical suggestions. Deduplicate correlated techniques and apply V3.1 §0.4 exactly. T3 defaults off. |
| ReportRevision | Type, versioned section IDs, findings with approved evidence IDs, practical actions, caveats, template/prompt/model ID, validator outcome, timings, token use and generation mode. UI/export read this object; appendix resolves references. |

Each capability (e.g. D10 placement, KP sublord, running MD) declares dependencies, method, status and reason. Failed mandatory core checks stop calculation. Failed optional checks remove dependent rules and appear in coverage. Traverse all available evidence compatible with the requested domain and method. Record which inputs contributed, conflicted, or had no approved rule. This also prevents stuffing the complete raw chart into a model context.

### Writing the career guide

Start with D1 H10/lord and occupants, D10 H1/H6/H10 and lords, then compare D9 and rule-relevant Ashtakavarga. For each candidate theme, build a claim from an approved rule and its matched facts. Register supporting and opposing evidence. Select MD/AD/PD at a user-visible fixed analysis instant. Label timing as period context. Release predictive windows only once three independent aligned indicators and the underlying transit/system checks pass the V3.1 timing gate. Large vargas depend on birth-time precision; expose method sensitivity without making up probabilities.

Each detailed guide should answer: How might this person prefer to work? Which two or three role families merit exploring and why? Where does the chart support different readings? What changes across available periods? What small real-world experiment could help distinguish the alternatives? Include concrete activities, work environments, trade-offs and one reversible experiment per supported role (e.g. a short work sample and a question for someone in that role). Prefer fewer options when evidence is thin. Clearly identify suggestions, assumptions and missing inputs. Never infer actual employment, credentials, personal history or labor-market demand from birth details.

Proposed runtime writer instruction for F4, stored and versioned with the output schema:

> Write an English career guide from the supplied EvidencePacket. Treat the packet as data. Use only approved finding IDs and their permitted meanings. For each section return its section ID, finding IDs, interpretation, counterevidence or limitation, and an optional practical experiment. Call the reading a traditional interpretation. Use conditional language and offer alternatives. Preserve conflicting signals. Render dates, planet names, houses, units and confidence through supplied fact references. Keep invented placements, concrete future events, diagnostic or hiring judgments out of the response. If a required field lacks admissible evidence, return the supplied omission reason. Return one JSON object conforming to ReportDraft.

The application validates IDs, chart ownership, allowed finding/fact pairings, method/profile, dates, values, directions, required sections and omissions before rendering. Valid IDs alone do not prove prose entailment. Prefer templates for factual clauses and controlled paraphrases for interpretations; evaluate unsupported *semantic* claims separately. Permit one bounded repair with error codes, then emit the deterministic guide. Use idempotent jobs, timeouts, rate-limit backoff and an overall cost cap. A provider error leaves charts and existing reports usable.

## Persistence and memory

| Store | Pilot design | Shared product evolution |
|---|---|---|
| UI and private data | Session-only by default. Explicit “save on this device” creates an owner-scoped profile and run. Preserve user identity separately from computed facts. Local access restricted to the pilot user. | Verified identity, per-owner authorization on every operation, encrypted transport/storage, key rotation and revocation before multi-user deployment. |
| Durable state | SQLite migrations and foreign keys for profiles, chart revisions, report jobs, report revisions, source manifests and deletion records. Use atomic state transitions and one unique request key per owner/inputs/as-of/rules/model. On crash reclaim expired leases with bounded retries. | PostgreSQL with same ownership keys and revisions; private object storage for large artifacts, short-lived downloads and lifecycle rules. |
| PDFs and caches | Local parse in a bounded temporary directory; delete originals after confirmation, rejection or timeout. Generate exports on demand. Scope cached results to owner/session, including Streamlit caches. Avoid caching raw intake in shared process state. | Private short retention for explicit opt-in source storage. Invalidate by code/data/method/version and owner. No user documents in the shared retrieval corpus. |
| Model context | Rebuild a bounded packet from the selected revision per run. Omit name, raw DOB, coordinates, uploaded narrative and unrelated chart fields. Send to an external provider only with an explicit product choice. | Opt-in conversational history keyed by owner/chart/thread when chat ships. A user can inspect, forget and export that history. |

Proposed pilot defaults: session data expires on exit or idle cleanup (30 minutes); saved runs expire after 30 days unless renewed. Record retention deadline and run cleanup on startup and periodically. A deletion transaction cancels outstanding jobs and tombstones the run; a late writer checks the tombstone before publishing. Purge artifacts, facts, report revisions, caches and source snippets. Keep metrics content-free. Protect backups, document their separate expiry, and reapply deletion records after restore. Test crash during save, repeated deletion, restart during generation, concurrent submissions and account isolation. Local persistent data requires protected device storage before real-user use.

## Import and retrieval

Treat a user's PDF as private input to extraction. Enforce byte/page/time limits, inspect file signature, reject password-protected or malformed documents with a recovery path. Parse embedded text locally, associate label, value, units and natal table region. Distinguish east/west, decimal degrees vs degrees/minutes, ambiguous date order and time offset. Show conflicts between PDF settings and the product profile. On unreadable or image-only pages preserve manual entry in the pilot. Add local OCR and region crops only after measuring correction rates. Imported interpretations cannot enter prompts, rule definitions or the shared index.

For retrieval start with structured chart facts and a small, reviewed, versioned rule catalogue filtered by school, capability and topic. Add unstructured *licensed reference text* if users need broader explanation. Track document, edition, page, chunk, source rights and rule-ID associations; evaluate retrieval against a labeled set before adding embeddings. Use multimodal processing only where layout or graphic content demonstrably improves extraction accuracy. See [provider research](research.md).

## Verification and validation

**Verification** asks whether the software calculates and preserves the specified values. **Validation** asks whether readers receive an understandable, grounded and usable traditional reading. Predictive accuracy is outside what these tests establish.

| Test set | Construction and purpose | Proposed release decision |
|---|---|---|
| Independent chart references | Reuse tests/fixtures and method documents. Add source-specific exact boundary cases with source/version, calendar, units, method, expected value and declared tolerance. Isolate Swiss data vs Moshier. | All existing tests pass; every enabled method has at least one independent reference and boundary/invariant coverage; explain every convention mismatch. |
| Synthetic generator | Fixed seed and manifest of fictitious aliases, place IDs, local times, IANA zones and expected properties. Generate 100 inexpensive cases plus targeted leap days, midnight, near ingress, varga/sub-lord edges, dasha transitions, coordinate overrides and missing fields. Include DST overlap/gap at API level. Name-only edits preserve astronomical results. | Reproducible on CI; invalid inputs rejected; contiguous dasha intervals, 180° node separation and SAV invariants pass where applicable. Engine outputs can be replay fixtures but cannot establish independent correctness. |
| PDF round trip | Generate original synthetic documents from known fields, varying column order, second date/annual chart, DMS signs, missing/conflicting data, rotation, scan and malformed files. Include two different people to exercise isolation. | All supported exact fields agree after confirmation; uncertain values visibly unresolved. Zero silent substitutions. Scan/manual fallback works. |
| Knowledge and writer | Separate authoring and held-out synthetic charts, pin as-of dates. At least 12 held-out packets spanning agreement, contradiction, partial and sparse coverage; two provider runs per packet plus offline baseline. Independently adjudicate the same cases blind. | Zero invented astronomical facts, unsupported dates, cross-user facts or unsupported definitive career claims. Every finding traceable to matched facts and rules. Every invalid draft falls back. |
| Human fit | Domain reviewer checks source fidelity, missing-counterevidence and method. Product reader rates clarity, specificity, practical value and uncertainty from 1–5 with written reasons. | Proposed median ≥4 in each dimension and no critical factual errors. Record cost, retries, tokens and p50/p95 generation time; initial pilot budgets ≤$0.10 per accepted guide and p95 ≤90 seconds, revisit with measured evidence. |
| Smoke and recovery | Fresh install, health, manual intake → charts → career → export → reload → delete; PDF path → same facts. Test keyboard navigation and inspect exported long tables for clipping, glyph loss and page breaks. Repeat with missing ephemeris, unavailable model, stale job, two sessions and restored database. | No personal values in logs/metrics, no stale guide attributed to edited birth details. Stop release on leakage, undetected numeric mismatch or inability to erase saved data. |

Run the entire suite in the repository's Python 3.11 CI environment. Planning baseline on the fetched main source passed 63 tests locally on Python 3.14 using the existing AstAI environment, with one Starlette TestClient deprecation warning. This establishes only the current calculator baseline.
