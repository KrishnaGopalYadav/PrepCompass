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


## CI evidence refresh — 9 December 2026

**Acceptance commit:** `ad27a99010a14d9656dbdfbe2278672799c4e412` (current `main` at time of refresh).

The following GitHub-hosted clean-runner checks completed successfully against the acceptance commit or its immediately preceding PR head:

| Check | Run | Result | Evidence |
|---|---:|---|---|
| Backend unit/integration suite | 48227431341 | PASS — 265 passed, 1 skipped | [Backend tests](https://github.com/KrishnaGopalYadav/PrepCompass/actions/runs/48227431341) |
| PostgreSQL integration | 48227431386 | PASS — PostgreSQL 16, schema initialization, SQLite-to-PostgreSQL migration probe, backup/restore drill, backend suite (265 passed, 1 skipped) | [PostgreSQL integration](https://github.com/KrishnaGopalYadav/PrepCompass/actions/runs/48227431386) |
| Frontend production build | 48227431396 | PASS | [Frontend build](https://github.com/KrishnaGopalYadav/PrepCompass/actions/runs/48227431396) |
| Platform shell checks | 48227431356 | PASS — mobile configuration and desktop shell builds; platform-specific unavailable runner steps are skipped by workflow design | [Platform shell checks](https://github.com/KrishnaGopalYadav/PrepCompass/actions/runs/48227431356) |
| Clean Docker Compose browser journey | 48227057488 (PR #75 head; same tested source tree before merge commit) | PASS — isolated PostgreSQL/API/frontend stack started, API/frontend health verified, 5 browser acceptance tests passed | [Browser acceptance](https://github.com/KrishnaGopalYadav/PrepCompass/actions/runs/48227057488) |

The PostgreSQL restore drill reported restoration of 75 tables and a matching SHA-256 checksum for a synthetic document-store file. The migration probe confirmed two SQLite rows were imported and validated in PostgreSQL.

### Updated interpretation

- The core automated candidate journey, clean Compose startup, PostgreSQL schema/migration path, synthetic database/document backup-restore drill, frontend build and backend suite now have CI evidence.
- These results supersede the earlier blanket **NOT RUN** labels for the automated candidate journey, clean Compose startup, PostgreSQL migration and synthetic restore workflow.
- They do **not** prove production content completeness, a live 12-month official current-affairs archive, paper-by-paper PYQ completeness, classification accuracy against an independently adjudicated gold set, or every frontend route's populated/empty/error/loading behavior.
- The live `phase12_evidence_audit.py` report has not been generated against a populated, representative release database in this run. No content coverage percentage is asserted.
- A full manual responsive/accessibility sweep and HTTPS staging cookie/CORS test remain unverified; staging was intentionally not provisioned.
- The assistant-side container could create a Python virtual environment but could not clone/install the repository because outbound DNS/network access to GitHub is blocked in that environment. The executable test evidence above is from the repository's isolated GitHub-hosted runners, not a claim that this assistant-side venv ran the repository.

**Release decision:** Core Phase 1–2 application and infrastructure test suites are green, but Phase 1–2 are not declared fully release-complete until the live content audit, independently reviewed classification benchmark and full route-state acceptance evidence are produced. Keep Phase 3 PRs isolated until those evidence gates are closed or explicitly waived by the product owner.
