# Phase 1 + Phase 2 release acceptance gate

**Audit date:** 8 December 2026  
**Repository ref:** `main` at the time of audit  
**Purpose:** prevent a code-presence claim from being mistaken for a fully accepted, user-ready product.

## Current evidence

| Area | Evidence in repository / CI | Release status |
|---|---|---|
| Authentication and account-scoped records | FastAPI auth/session implementation; account-scoped planner, assessments, learning and private uploads | Implemented; manual multi-account acceptance still required |
| Planner and study logging | Planner, daily plan, study-log routes and APIs | Implemented foundation; full target-year plan quality and edge-case acceptance still required |
| Exam/syllabus catalogues | UPSC CSE, IFoS, UPPSC PCS and ACF/RFO catalogues and stable taxonomy | Partial content coverage; catalogue existence is not official-cycle completeness |
| Source/PYQ discovery | Allowlisted acquisition, retries, provenance, source registry, question staging | Implemented mechanism; archive completeness and successful-fetch coverage remain unverified |
| Automatic classification | AI-assisted and deterministic exam/stage/paper/topic mapping with confidence and review state | Implemented mechanism; low-confidence records must remain visibly unresolved |
| PDF extraction/OCR | Rights-gated PDF pipeline, page hashes/locators, text extraction and optional OCR | Implemented mechanism; scanned, multi-column, diagram and table-heavy papers require quality checks |
| PYQ review and mocks | Question approval, answer-key version snapshots, timed account-scoped attempts and results | Implemented; coverage is bounded by approved records and manual acceptance is outstanding |
| Current affairs | Feed ingestion, review workflow, exam-specific mapping, editions and source links | Implemented foundation; freshness, publisher coverage and editorial accuracy need operational verification |
| RAG / study assistant | Lexical + optional local semantic retrieval, citations, strict citation-ID validation and retrieval-only fallback | Implemented foundation; benchmark quality and source coverage require evaluation |
| Adaptive learning | Scored-response topic aggregates, spaced revision and accepted weekly proposals | Implemented foundation; long-term learner-value validation remains |
| Desktop/mobile shells | Capacitor and Tauri projects with cross-platform CI | Build validation in progress; shells are not yet packaged, signed, distributed or store-published |
| Production operations | Docker local runtime and CI; PostgreSQL integration workflow | Local/developer foundation; backup restore drill, deployment, monitoring, secrets and operational runbooks require environment-level verification |

## CI evidence captured during this audit

- Backend tests: passed on the latest main commit.
- Frontend production build: passed on the latest main commit.
- PostgreSQL integration: passed on the latest main commit.
- Mobile iOS and Android shell build jobs: passed in the platform workflow.
- Desktop Linux and Windows shell checks: passed.
- Desktop macOS shell check: still running at audit time.

A passing CI suite verifies the covered automated checks only. It does not prove every page has populated real-world data, every source has been acquired, or that a fresh local installation has been manually accepted end to end.

## Phase 1 + 2 exit criteria (must all pass before calling the product fully accepted)

1. Fresh-install runbook succeeds on a clean machine with the documented Docker ports and no dependency on stale local volumes.
2. Registration, login, logout, session expiry and two-user data isolation are manually verified.
3. Every primary route has loading, empty, error and populated states; no dead navigation or placeholder screen remains.
4. Candidate workflow requires only exam/attempt selection and study logging. Classification, mapping, extraction and index maintenance are automatic; uncertain data is transparently quarantined for internal review rather than delegated to candidates.
5. Each exam has a coverage dashboard that distinguishes discovered, fetched, extracted, classified, approved and assessed content. Never label a catalogue as complete without source-level evidence.
6. Official syllabus and notification versions are cycle-specific. A future exam cycle remains provisional until the relevant authority publishes it.
7. PDF rights, upload ownership, OCR quality, paper identity and answer-key provenance are enforced before a question enters a scored mock.
8. A complete timed mock can be started, resumed, submitted, scored and reviewed; provisional/unverified keys are not scored.
9. Current-affairs items are deduplicated, dated, linked to publisher sources, mapped separately per exam, and never silently treated as verified facts.
10. Knowledge index refresh, citations, insufficient-evidence fallback and account isolation are verified against real indexed sources.
11. Backup and restore are tested against a non-empty database and document store; rollback instructions are exercised.
12. Frontend, backend, PostgreSQL integration and all platform CI jobs are green; local smoke tests confirm actual container health and API reachability.

## Work still required to close Phase 1 + 2

- Complete the macOS desktop CI job and rerun the consolidated platform workflow.
- Run the fresh-install and full browser smoke-test checklist against the current `main` build; CI does not substitute for this.
- Verify data population and coverage per exam from the running database, including successful fetches and approved question counts. Do not infer coverage from seed JSON or route presence.
- Exercise backup/restore and rollback with both PostgreSQL data and uploaded PDF files.
- Confirm that the user-facing workflow has no manual classification/mapping step; internal low-confidence review remains a quality safeguard.
- Validate empty/error/loading states and mobile/tablet layout on the running product.
- Record the resulting acceptance evidence and only then mark Phase 1 + 2 fully complete.

## Phase 3 commencement

Phase 3 work may proceed in parallel as an isolated branch, but Phase 1 + 2 must remain release-blocked until every exit criterion above is evidenced. Phase 3 must not be described as a substitute for unresolved Phase 1 + 2 release gates.
