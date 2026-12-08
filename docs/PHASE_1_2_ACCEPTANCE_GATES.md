# Phase 1 + Phase 2 release acceptance gates

**Audit date:** 8 December 2026  
**Purpose:** distinguish implemented mechanisms and passing CI from verified, user-ready product behavior.

## Evidence status

| Area | Current evidence | Status |
|---|---|---|
| Authentication and account-scoped records | Auth/session implementation and account-scoped planner, assessment, learning and private uploads | Implemented; manual multi-account acceptance required |
| Planner and study logging | Planner, daily plan, study-log routes and APIs | Foundation implemented; target-year plan quality and edge cases need acceptance |
| Exam/syllabus catalogues | UPSC CSE, IFoS, UPPSC PCS and ACF/RFO catalogues and taxonomy | Partial coverage; catalogue presence is not official-cycle completeness |
| Source/PYQ acquisition | Allowlisted acquisition, provenance, retry and source registry | Mechanism implemented; successful fetch coverage must be verified in live DB |
| Automatic classification | Deterministic and AI-assisted mapping with confidence/review state | Mechanism implemented; low-confidence records must remain visible and quarantined |
| PDF extraction/OCR | Rights-gated PDF pipeline, page hashes/locators and optional OCR | Implemented; scanned and complex page quality requires sampling |
| PYQs and mocks | Approval, answer-key snapshots, timed attempts and results | Implemented; real approved coverage and end-to-end scoring need verification |
| Current affairs | Feed ingestion, review, exam mapping, editions and sources | Foundation implemented; freshness and editorial quality need operational verification |
| RAG / study assistant | Lexical and optional local semantic retrieval, citations and fallback | Foundation implemented; benchmark quality and source coverage remain unmeasured |
| Platform shells | Capacitor and Tauri projects with CI | Build checks do not equal signed or store-published releases |
| Operations | Docker, PostgreSQL integration and CI | Backup/restore, deployment, monitoring and rollback drills remain |

## CI evidence

Automated CI checks cover backend tests, frontend build, PostgreSQL integration, browser acceptance and platform workflows. Passing checks validate only the cases exercised. They do not prove every page is populated, every official source is acquired, or a clean installation has been manually accepted.

## Phase 1 + 2 exit criteria

1. Fresh install succeeds on a clean environment with documented ports and no stale-volume dependency.
2. Registration, login, logout, expiry and two-account data isolation are manually verified.
3. Every primary route has loading, empty, error and populated states, with no dead navigation.
4. Candidate workflow requires exam/attempt selection and study logging, not manual classification or mapping. Ambiguous records are internally quarantined.
5. Per-exam coverage distinguishes discovered, fetched, extracted, classified, approved and assessed content.
6. Official syllabus and notification versions are cycle-specific; future cycles remain provisional until published.
7. Rights, ownership, OCR quality, paper identity and answer-key provenance are checked before scored mock use.
8. Timed mock can be started, resumed, submitted, scored and reviewed; unverified keys are not scored.
9. Current affairs are dated, deduplicated, source-linked and mapped per exam without silently promoting unverified claims.
10. Knowledge index refresh, citation validity, insufficient-evidence fallback and account isolation are tested on real indexed sources.
11. Backup and restore are exercised against non-empty PostgreSQL data and document storage; rollback is tested.
12. Backend, frontend, PostgreSQL, browser and platform checks are green and local smoke tests confirm API/container health.

## Remaining operational work

- Run live database evidence audit for all four exam families and the rolling current-affairs period.
- Populate and adjudicate a balanced PYQ classification gold set; do not use model predictions as ground truth.
- Build a human-labelled RAG relevance set for each exam and stage; run lexical, semantic and hybrid retrieval comparisons.
- Complete fresh-install, browser, two-user isolation, responsive UI and populated/empty/error-state acceptance.
- Exercise PostgreSQL and document-store backup/restore and rollback.
- Retain audit JSON, benchmark reports and manual acceptance records with the release.

Phase 1 + 2 remain release-blocked until the evidence above is attached and reviewed. Phase 3 evaluation work does not waive these gates.
