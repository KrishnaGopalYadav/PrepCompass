# Phase 1–2 validation status — initial repository audit

Date: 2026-12-08  
Base: `main` at `684339170d31385afa913b863ccbb5780311fa93`

## Scope and evidence standard

This is a **static repository/configuration audit**, not a claim that the application has passed a live browser, Docker, data-coverage or restore test. CI results establish only the checks those workflows execute. The final acceptance record must attach command output, test reports, screenshots or other reproducible evidence for every gate in `docs/PHASE_1_2_ACCEPTANCE_GATES.md` (or the linked release-gate issue).

## Findings

| Area | Initial status | Evidence / gap | Required next action |
|---|---|---|---|
| Main CI | Pass (reported in repository release audit) | Backend, PostgreSQL integration, frontend build and platform-shell workflows were green at the audited main commit | Preserve run links and rerun against the final acceptance commit |
| PR #54 CI | Pass | Backend, PostgreSQL integration and frontend build passed at `d9f296fdec00b2bb56cd419f679d65c2528e348a` | Keep isolated; do not merge until Phase 1–2 exit criteria pass |
| Docker Compose | Partial | Compose has PostgreSQL healthcheck and API healthcheck; no independent clean-install evidence captured in this audit | Execute fresh clone + `docker compose up --build`, inspect all service health and logs |
| Frontend API origin | Deployment blocker | Compose build bakes `http://localhost:8011` into `NEXT_PUBLIC_API_BASE_URL`; this is suitable only for local browser access and must be replaced with the public staging API URL at image build time | Set staging build-time variable and test login/API calls from an external browser |
| Container publishing | Defect found and fix proposed | API Dockerfile expects repository-root paths (`backend/requirements.txt`, `backend/app`), while release workflow used `context: ./backend`; that context cannot satisfy the COPY paths | Fix workflow build context to repository root and specify `backend/Dockerfile`; validate image build in CI |
| PostgreSQL | Partial | PostgreSQL 16 is default in Compose; migration/import and pg_dump/pg_restore commands are documented | Run empty-db migration, upgrade/import, backup, restore to disposable DB, compare table counts and app behavior |
| Uploaded documents | Not verified | Compose mounts `backend/data`; DB backup helper backs up PostgreSQL or SQLite only, not the full data directory/document blobs | Identify all upload/artifact paths; implement consistent DB + file/object-store backup and restore drill |
| Authentication | Not verified | Secure cookie is false in the backend example for local HTTP; staging requires HTTPS, secure cookies, exact frontend/API origins and OAuth callback review | Validate registration, login, logout, expiry, cross-account isolation and secure cookie flags on HTTPS |
| Content population | Not verified | Documentation distinguishes discovered, pending-review and approved records; this audit did not execute source ingestion or reconcile cycle-by-cycle paper counts | Produce exam × cycle × paper coverage report with provenance and extraction/approval states |
| Classification | Not verified | Automated classification and fallback are described; no labelled validation corpus/accuracy report was inspected | Benchmark by exam/stage/subject/topic, preserve uncertainty and prevent silent overwrites |
| Assessments | Not verified | Timed mock workflow is documented; no full create-to-review browser test captured | Run timed assessment end-to-end using only approved questions/answer keys |
| Current affairs / RAG / adaptive | Not verified | Workers and scheduler configuration are present; source coverage, freshness, citation quality and user-specific retrieval were not live-tested | Execute scheduled ingestion, dedup, mapping, citation and account-boundary tests |
| UI completeness | Not verified | Frontend build success does not prove populated routes, correct empty/error/loading states or usable navigation | Browser-test every primary route at desktop/mobile widths and record screenshots |
| Deployment | Not ready | No staging environment, host credentials, public domain, secrets, object storage or deployed service health evidence is present in the repository | Follow the separate staging runbook; provision only after owner approval |

## Immediate defects / follow-up

1. Corrected API image build context in the isolated implementation PR.
2. Build frontend with the staging API origin; never ship a browser bundle containing localhost API URLs.
3. Make uploaded-file storage durable and back it up together with PostgreSQL.
4. Set HTTPS-only cookies and strict CORS/origin values for staging.
5. Run a repeatable clean-install and browser smoke suite.
6. Generate an evidence-backed content coverage and classification-quality report.

## Acceptance rule

Do not set Phase 1 + 2 to complete until every P0 gate is either passed with reproducible evidence or explicitly waived by the product owner. A CI-green badge, a documentation statement, or a populated database count alone is insufficient.
