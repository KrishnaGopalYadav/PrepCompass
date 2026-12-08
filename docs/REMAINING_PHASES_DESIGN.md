# PrepCompass remaining phase design and acceptance plan

Date: 2026-12-08  
Constraint: Phase 1 + 2 must be accepted before Phase 3 merges or later-stage production claims.

## Design principles

- Candidate workflow remains small: choose exams/attempt years, set study constraints, review recommendations and log actual study.
- Agents perform discovery, extraction, deduplication, classification, cross-exam mapping, indexing and freshness checks. Candidates are not asked to tag PYQs or syllabus topics.
- Uncertain, conflicting, low-confidence or rights-unclear material remains in an internal exception queue. Do not hallucinate paper identity, answer keys, official syllabus or source permissions.
- Every content item carries source URL, publisher, publication/issue date, retrieval time, content hash, licence/reuse basis, extraction version, classifier/model version, confidence, exam/topic mappings and approval state.
- AI remains free/local only; provider quotas, timeouts and fallback must never silently trigger paid billing.
- All user progress and private submissions are tenant-scoped; content ingestion and shared knowledge must not leak private data.

## Phase 1 — candidate core and workflow acceptance (P0)

**Scope:** account/session lifecycle, exam and attempt selection, preparation profile, rolling plan, syllabus browser, study log, dashboard and navigation.

**Remaining work:** fresh-install proof; full browser journey; session expiry and isolation; every route's populated/loading/empty/error state; responsive sidebar/theme/accessibility; safe plan edits and audit trail.

**Exit criteria:** a new account can configure multiple exams/attempt years, obtain a usable plan, browse the relevant syllabus, log study and see correct progress on desktop and mobile without dead controls or cross-account data exposure.

## Phase 2 — content acquisition, classification and assessments (P0)

**Scope:** official-source registry, source discovery, rights-aware acquisition, PDF/OCR extraction, paper reconciliation, syllabus/PYQ classification, answer-key provenance, internal exception queue, mock builder and timed runner.

**Remaining work:** reconcile all available official UPSC CSE/IFoS/UPPSC PCS/ACF-RFO papers by cycle/stage/paper; report missing/unavailable documents; benchmark automatic classification; cover multi-column/scanned/table/diagram/math PDFs; verify answer-key version history; validate timed assessment end-to-end.

**Data state machine:** discovered → fetched → rights-cleared → extracted → identified → classified → quality-checked → approved → assessment-eligible. Rejected/uncertain records retain reasons and cannot enter mocks.

**Exit criteria:** automated processing populates the candidate product from approved sources; candidates never manually classify content; all scored questions and keys have provenance and quality gates; mock lifecycle works end-to-end.

## Phase 3 — cited RAG study assistant (frozen until Phase 1–2 acceptance)

**Scope:** hybrid lexical/semantic retrieval, exam/stage filters, cited answer generation, insufficient-evidence behavior, source freshness and retrieval evaluation.

**Remaining work:** representative gold evaluation corpus; Precision@K/Recall@K/MRR and scope-leakage thresholds; citation entailment/locator checks; adversarial cross-exam and cross-account tests; stale-source invalidation; latency and provider failure handling.

**Exit criteria:** agreed retrieval thresholds pass on held-out evaluation data; every factual response cites retrieved permitted evidence; unsupported questions return an explicit evidence gap; zero tenant/scope leakage in regression tests.

## Phase 4 — current-affairs intelligence

**Scope:** scheduled official-source polling, deduplication, archival backfill, exam-specific relevance, cross-exam reuse, daily/weekly/monthly editions and revision links.

**Remaining work:** verify source adapters and archive coverage per month; resilient pagination/rate-limit/retry handling; publication-date normalization; mapping-quality benchmark; edition editorial-quality evaluation; stale-source alerts and source-health dashboard.

**Exit criteria:** scheduled runs are observable and idempotent; every item has source/date/provenance; relevance is independently mapped per exam; editions contain only approved items; missing months and source failures are visible.

## Phase 5 — adaptive learning and planning

**Scope:** topic mastery, retention/forgetting estimates, spaced revision, study-time allocation and weekly plan proposals.

**Remaining work:** calibration dataset; confidence-aware mastery; distinguish exposure from demonstrated mastery; model uncertainty; integrate mock results and study logs; explain every recommendation; user accept/reject/modify workflow.

**Exit criteria:** recommendations improve measured retention/assessment outcomes in a prospective pilot; no silent overwrite of user plans; every proposal explains evidence and uncertainty.

## Phase 6 — PYQ trends and answer intelligence

**Scope:** paper/topic trend analysis, question difficulty, attempt analytics, descriptive-answer feedback and Mains answer improvement.

**Remaining work:** verified multi-year question corpus; stable topic crosswalk; calibrated difficulty; rubric-based answer feedback benchmark; human-scored comparison; citation/factuality checks; progress history and exports.

**Exit criteria:** trend metrics are reproducible and paper-weighted; answer feedback is explicitly formative, rubric-linked and evidence-cited; no unsupported claims of official scoring equivalence.

## Phase 7 — platform/data reliability and cross-platform delivery

**Scope:** PostgreSQL operations, schema evolution, object storage, backup/restore, observability, security, web/PWA and native distribution.

**Remaining work:** automated DB + object-store backup; tested restore and rollback; migration compatibility checks; secrets rotation; rate limiting and abuse protection; data deletion/export; monitoring/alerts; load tests; signed Android/iOS/macOS/Windows releases and update channels.

**Exit criteria:** documented recovery objectives are met in a restore drill; migrations are reversible or backward-compatible; private data is protected; signed release artifacts pass platform smoke tests.

## Deployment workstream (separate from phase acceptance)

1. Deploy a dedicated staging environment from a staging branch, isolated database and isolated file storage.
2. Run migrations and seed only synthetic/test data; never copy personal study records to staging without explicit authorization.
3. Run smoke, browser, ingestion, security, backup/restore and rollback tests.
4. Promote an immutable release artifact only after sign-off.
5. Production launch requires a separate owner approval, domain, privacy/terms, email, monitoring, backups and recovery plan.

## Suggested implementation order

A. Finish Phase 1 candidate journey and route completeness.  
B. Finish Phase 2 official-source coverage, document extraction, classification quality and mock workflow.  
C. Complete database + document-store backup/restore and operational gates.  
D. Re-run full acceptance and only then unfreeze Phase 3.  
E. Deliver Phases 3–7 in dependency order, with Phase 4 data freshness feeding Phases 3, 5 and 6.
