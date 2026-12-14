# PrepCompass Phase 1–2 Release Audit

**Audit date:** 14 December 2026 (live staging addendum)  
**Audited branch:** `main`  
**Current main commit:** `753b5ab53f7e7af1992562699354ba4d7f466157`  
**Historical repository/CI baseline in Sections 2–6:** `41a45c2b2e7014b9907d23d8012e26fe7fbee563` (10 December 2026)  
**Purpose:** Establish the evidence-backed release baseline for the first India-focused version.  
**Status:** Engineering baseline refreshed; release remains **NOT CERTIFIED**.

## 1. Executive result

**Update:** The historical audit below has been supplemented with a live Railway and PostgreSQL snapshot in Section 7. Earlier statements that no staging environment existed describe the 10 December baseline and are superseded by that addendum. The latest main commit is newer than the backend deployment observed during the snapshot.

The repository now contains the candidate application foundation, four-exam preparation workflows, academic acquisition/classification modules, original study-material library, RAG and practice generation, PostgreSQL/Redis foundations, and a durable recurring agent scheduler/worker implementation.

This is materially beyond the earlier audit baseline. The latest main commit includes PR #89, which adds a PostgreSQL-backed agent/task ledger, recurring schedules, scheduler/worker modes, leases/heartbeats, retry and recovery, an outbox/inbox primitive, operational endpoints, and 18 registered recurring academic workflows.

**This audit does not certify Phase 1 or Phase 2 as complete.** The repository and CI can be inspected remotely, but the user's local Docker runtime, local database contents, configured AI-provider credentials, and a live staging environment are not accessible in this audit. The live evidence script must be run against the actual release database before any content-completeness claim.

## 2. Current repository and CI evidence

### 2.1 Mainline snapshot

| Item | Verified evidence |
|---|---|
| Main commit | `41a45c2b2e7014b9907d23d8012e26fe7fbee563` |
| Open pull requests | 0 at audit time |
| Schema migration ledger | `0001` through `0014` |
| Database | PostgreSQL 16 primary; SQLite compatibility paths |
| Cache | Redis 7, cache-aside and bounded connection pooling |
| Agent runtime | Separate scheduler and worker Compose services |
| Recurring academic workflows | 18 schedule definitions in worker source |
| Logical specialist registrations | 9 definitions in agent registry |
| First-party study materials | 18 manifest-validated original modules; 46 topic mappings; all 18 have source references |
| Canonical architecture | `docs/HIGH_LEVEL_DESIGN.md` and `docs/LOW_LEVEL_DESIGN.md` |

### 2.2 CI on the audited main commit

GitHub Actions push runs associated with the audited commit returned:

| Workflow | Run | Result |
|---|---:|---|
| Backend tests | 48606156200 | PASS |
| Frontend build | 48606156236 | PASS |
| PostgreSQL integration | 48606156154 | PASS |
| Environment isolation | 48606156286 | PASS |
| Platform shell checks | 48606156304 | IN PROGRESS when inspected |

The successful checks are CI evidence only. They do not prove a live staging deployment, real external source ingestion, populated release data, cross-account UI acceptance, or operational worker cycles. The platform-shell matrix was still running when this audit snapshot was refreshed.

## 3. Phase 1 — candidate application acceptance

| Gate | Repository evidence | Current assessment |
|---|---|---|
| Registration, authentication and sessions | Account/access foundation and API tests | Implemented foundation; fresh-install and browser journey still required |
| Multiple exam targets | Candidate target and planner modules | Implemented foundation; end-to-end multi-exam acceptance required |
| Five-year planning | Planner supports target years; API validates configured year range | Partial; verify real 2028–2031 plans and edge cases against current date |
| Daily planner and study logging | Planner, task completion and study-session APIs | Implemented foundation; browser acceptance required |
| Dashboard and diagnostics | Diagnostics engine and candidate views | Implemented foundation; populated-account validation required |
| Syllabus and study-material screens | Catalogue and materials APIs/UI | Partial; empty/incorrect data and exam filters must be tested against populated DB |
| PYQ and practice screens | Acquisition, classification and practice APIs | Partial; paper-level completeness and answer-key provenance unproven |
| Notifications | Inbox, preferences and delivery workflows | Implemented foundation; real provider delivery and consent validation required |
| Cross-account privacy | User-scoped access foundation and tests | CI foundation; adversarial isolation checks required | 
| Browser origin security | Environment-aware origin resolver; loopback origins filtered outside staging/production | Implemented foundation; new regression tests in latest CI | Verify exact deployed HTTPS origins and native-client origin behavior |
| Responsive browser routes | PR #76 added 20-route desktop/mobile smoke coverage | Historical route-level evidence; rerun on current main and populated staging |

**Phase 1 exit criteria:** A clean install must complete registration → exam selection → plan generation → daily task completion → study log → dashboard/diagnostics → logout/login persistence, on desktop and mobile, with no broken primary route and no cross-account data leakage.

## 4. Phase 2 — academic data and intelligence acceptance

| Gate | Repository evidence | Current assessment |
|---|---|---|
| Four target exam catalogues | UPSC CSE, IFoS, UPPCS, ACF/RFO identifiers and source mappings | Present; authority/cycle correctness and coverage require live audit |
| Official source registry | Curated official source catalogue and acquisition pipeline | Partial; recent worker logs previously showed SSL/provider failures |
| Syllabus coverage | Catalogue, syllabus snapshots and coverage reports | Partial; verify per exam, cycle, stage and topic |
| PYQ acquisition | Discovery, extraction and automatic classification pipeline | Partial; actual paper/year/stage coverage and answer-key evidence required |
| Automatic classification | Deterministic fallback plus AI classification and mapping | Implemented pipeline; accuracy requires a human-adjudicated gold set |
| Current affairs | Feed/archive ingestion, relevance mapping and editions | Partial; 365-day archive freshness and per-exam relevance must be measured |
| Original study material | Manifest-backed first-party modules and exam/topic mappings | Seed library; not comprehensive syllabus coverage |
| Topic material generation | Source-grounded generation workflow | Implemented foundation; verify evidence threshold, quality and publication review |
| RAG | Lexical/semantic retrieval and citation validation | Implemented foundation; run a representative relevance/citation benchmark |
| Practice questions | Evidence-grounded generation and answer submission | Implemented foundation; benchmark factual correctness and exam alignment |

The current manifest was inspected directly on main and contains 18 original modules across 14 subject domains. Manifest-level exam coverage is 12 modules mapped to UPSC CSE, 13 to IFoS, 13 to UPPCS and 15 to ACF/RFO; these are overlapping mappings, not unique per-exam counts. The manifest contains 46 topic mappings and source references on all 18 modules. This is useful measurable seed coverage, but module-to-exam presence is not a syllabus-completeness metric.

The existing `backend/scripts/phase12_evidence_audit.py` is the authoritative observational audit entry point. It reports syllabus evidence by exam, official source acquisition state, archive coverage, material coverage, PYQ/document counts, answer-key status, current-affairs date range, registered agent count, recurring schedule counts, due schedules, task states and pending outbox events. It intentionally does not certify completeness merely because a catalogue entry or URL exists.

### Required content evidence

For each of the four examinations, the release report must include:
- current syllabus version and authority/source evidence;
- syllabus topic coverage by stage/paper, including uncovered topics;
- official PYQ paper coverage by year/stage/paper, extracted-question counts and classification rates;
- answer-key status and provenance, separating approved from unreviewed keys;
- source acquisition success/failure and last successful fetch timestamps;
- original material coverage by canonical topic, language, source provenance and review state;
- current-affairs date range, source freshness and exam relevance mappings;
- RAG retrieval and citation metrics from a non-empty, independently labelled gold set.

No fabricated PYQ, unverified answer key, or unlicensed coaching content may be used to make a coverage target appear complete.

## 5. Agentic workflow acceptance

PR #89 provides a durable execution foundation:
- persistent agent registry and task ledger;
- idempotent task enqueue;
- atomic task claims and lease tokens;
- heartbeat, completion and attempt history;
- retry/backoff, dead-letter and expired-lease recovery;
- transactional success outbox and consumer inbox deduplication;
- recurring schedule persistence and scheduler/worker separation;
- token-protected operational endpoints.

The worker source registers 18 recurring workflows across current affairs, official exam and syllabus monitoring, knowledge refresh, PYQ discovery/mapping/classification, source acquisition/classification/PDF processing, topic material/practice generation and notification delivery/intelligence.

**Not yet proven operational:** actual Compose rebuild/start on the target host, successful PostgreSQL schedule creation, task execution over multiple cycles, provider/source success, crash/restart recovery in the deployed environment, alerting, backlog management, and multi-replica contention under real PostgreSQL concurrency.

The outbox dispatcher is an at-least-once local primitive. The current worker code includes placeholder handlers for internal lifecycle event types; this is not a broker-backed event bus or proof of downstream business consumers. Workflow DAGs, tenant quotas/fair scheduling, cross-region dispatch and a full operator console remain outside this increment.

## 6. Staging acceptance — not yet evidenced

An updated Railway staging runbook is now present at docs/STAGING_DEPLOYMENT_RAILWAY.md. PR #94 adds a staging-only combined backend supervisor that starts the API, waits for its health endpoint (and therefore schema initialization), then starts one scheduler and one worker sharing the same persistent /app/data volume. PR #95/#96 make loopback browser origins environment-aware: staging/production filter localhost, while the explicitly local release-candidate Compose profile retains its configured port-3012 origins. This is a single-instance staging workaround: the current document/PDF pipelines store local filesystem paths, and a shared S3-compatible object-storage adapter is not yet implemented. Do not split or horizontally scale API/worker services until that adapter and migration are complete. No staging URL, deployment identifier, live health response, populated staging database report, HTTPS/browser run, real document restore report or staging worker-cycle evidence was available in this repository audit.

Required staging evidence:
1. Dedicated staging environment and isolated credentials/database; attach a persistent /app/data volume to the combined staging backend runtime.
2. Successful migration from a clean database and a repeatable upgrade path.
3. Release population command executed with synthetic data disabled.
4. Phase 1–2 evidence report saved as a release artifact.
5. API, web, scheduler and worker health checks green.
6. At least two recurring scheduler ticks and successful task executions for representative workflows within the combined staging backend runtime.
7. Browser acceptance on desktop and mobile against populated staging.
8. Cross-account isolation and authorization checks.
9. Database plus document/object backup and an actual restore drill.
10. HTTPS, secrets, CORS, provider quotas, logs, alerts and rollback procedure verified.

## 7. Reproducible local validation commands

From the repository root:

```bash
docker compose up -d --build
docker compose ps
docker compose logs --tail=200 api current-affairs-worker agent-worker
docker compose exec -T api python scripts/phase12_evidence_audit.py --target-year 2028
```

The audit command writes `artifacts/phase12-evidence-report.json` inside the API container unless an alternate output is supplied. Preserve the report from the release environment and inspect all four exam sections; do not treat a successful process exit as a release PASS.

Durable scheduler/worker operation is configured as separate Compose services. Keep one logical scheduler and scale worker replicas only after measuring database pool budgets and queue behavior.

## 8. Release decision

**Current decision: NO-GO for public v1; GO for controlled staging validation.**

The code and CI foundations are substantial, but public release remains blocked by the following evidence gaps:

- fresh-install and populated-data candidate journey on current main;
- live four-exam content coverage report;
- independently labelled PYQ classification and RAG evaluation sets;
- real source/provider success and current-affairs freshness;
- durable scheduler/worker runtime verification on PostgreSQL;
- staging deployment, HTTPS/browser acceptance and account-isolation checks;
- database and document backup/restore drill;
- final security and operational review.

## 9. Next execution order

1. Reconcile this audit against current source and CI after every merged release PR.
2. Run the live database evidence script and fix source/data acquisition failures before expanding content volume.
3. Run clean-install and populated-data browser acceptance for all primary candidate routes.
4. Verify all 18 recurring workflows on PostgreSQL; add missing alerting and meaningful event consumers before claiming full agent autonomy.
5. Execute staging deployment and the full staging acceptance checklist.
6. Re-run the complete release gates and issue a signed PASS/FAIL/NOT RUN report.

The first release should be a reliable India-focused cell for the four target examinations. Billion-user and global multi-region capacity remains a later qualification programme, not a v1 launch gate.


## 10. Current-main verification addendum — 10 December 2026

This addendum supersedes the repository/CI snapshot values above where they differ. The historical audit evidence remains preserved as a point-in-time record.

| Item | Current verification |
|---|---|
| Current main commit | `2946d02174de8bf53dd01832d03a49e6784a2c4c` |
| Open pull requests | 0 |
| Push workflow run | `48606550853` — platform shell matrix |
| Backend tests | Run `48606551070` — PASS |
| Frontend build | Run `48606551125` — PASS |
| PostgreSQL integration, including DB/document-store backup/restore test | Run `48606550998` — PASS |
| Environment isolation | Run `48606550970` — PASS |
| Platform shell matrix | Windows, macOS and Linux desktop; Android native; mobile config — PASS. iOS native job `149367215487` remains QUEUED at this snapshot. |

The PostgreSQL CI job explicitly completed schema initialization, SQLite-to-PostgreSQL migration verification, and a PostgreSQL plus document-store backup/restore exercise. This is stronger automated evidence than the earlier snapshot, but it is still a CI fixture test; it does not substitute for a restore drill against the actual populated staging environment.

### Current release decision

**Public v1 remains NO-GO. Controlled staging validation remains the next milestone.** The current-main CI checks listed above are green except for the queued iOS native job. No Railway environment, staging URL, live release database, provider credentials, populated staging report, real browser session, or staging worker-cycle evidence has been supplied to this audit. Therefore the live acceptance gates remain BLOCKED / NOT RUN rather than passed.

### Work required to close the next milestone

1. Complete the queued iOS native CI job and verify the entire platform matrix concludes successfully.
2. Deploy the documented isolated staging topology after the hosting account is connected and staging resource creation is authorized.
3. Run the bounded release population command with synthetic data disabled; retain its JSON report.
4. Run `phase12_evidence_audit.py` against the populated PostgreSQL database and review all four exam coverage sections, source failures, current-affairs freshness, PYQ mappings, answer-key provenance and agent runtime state.
5. Execute the candidate browser journey, route-state checks and cross-account isolation tests against staging.
6. Observe at least two scheduler ticks and representative successful/failed/retried worker tasks; verify restart recovery.
7. Perform a staging database plus document-store backup and restore into a separate recovery target.
8. Publish a signed evidence report with PASS / FAIL / BLOCKED / NOT RUN for every release gate. Do not close the Phase 1–2 acceptance issue until all P0 gates pass and remaining P1 gates are explicitly accepted.

### External dependency boundary

The repository can be improved and GitHub CI can be monitored without staging credentials. Actual staging provisioning, deployment, external source/provider execution, populated-data browser acceptance and the live restore drill cannot be completed from repository access alone. They require the authorized hosting connection and environment secrets. Do not claim these steps are complete until their outputs are attached to the release evidence.


### CI retry update — 10 December 2026

The previously queued iOS job was retried successfully at the GitHub Actions API level. The replacement iOS native job is `149370766137` and remains `queued` at the latest check; no conclusion is available yet. All other platform jobs in run `48606550853` completed successfully, including Windows/macOS/Linux desktop, Android native and mobile configuration. The platform matrix therefore remains pending, not passed. Continue to treat the iOS result as an open CI gate until GitHub reports a completed successful job.


## 7. Live Railway staging update — 14 December 2026

The live staging snapshot, database observations, cache findings, current-affairs acquisition failures, backup gaps and remaining release gates are recorded in [Section 19 of the canonical LLD](LOW_LEVEL_DESIGN.md#19-live-staging-evidence-addendum--14-december-2026).

### 7.1 Latest main and deployment reconciliation

- PR #107 (current-affairs feed error diagnostics) was merged as `753b5ab53f7e7af1992562699354ba4d7f466157`.
- The following PR checks passed: backend tests, frontend build, PostgreSQL integration, Railway staging image build, environment isolation and browser acceptance.
- PostgreSQL integration CI includes a PostgreSQL/document-store fixture backup/restore exercise; it is not a live staging restore.
- The backend deployment for `753b5ab` was created in Railway but was still `WAITING` for CI at the time of inspection. The previously successful backend deployment at `7c123b3` remained the live backend.
- The frontend service, PostgreSQL and Redis were online.

### 7.2 Release gate status

| Gate | Status | Evidence / remaining work |
|---|---|---|
| Mainline CI for PR #107 | DONE | All six listed checks passed. |
| Railway backend on latest main | BLOCKED | Deployment `25ae5247` was waiting for CI; verify final deployment and health before treating PR #107 as live. |
| PostgreSQL connectivity | DONE | Live database inspection succeeded; no blocked queries at snapshot. |
| PostgreSQL concurrency health | PARTIAL | Two deadlocks and duplicate indexes require investigation. |
| Redis connectivity and commands | PARTIAL | Application cache commands observed; TTL/invalidation and hit-rate effectiveness remain unproven. |
| Scheduler registration | DONE | 18 persisted schedules observed. |
| Meaningful agent event consumption | FAILED | Enqueued/succeeded outbox events use no-op callbacks. |
| Current-affairs acquisition | FAILED | PIB feed poll returned zero entries and zero new items with repeated `ValueError`. |
| RAG data population | FAILED | `knowledge_chunks` had zero rows at snapshot. |
| PYQ and syllabus completeness | PARTIAL | Discovery and syllabus records exist; extraction, mapping and coverage acceptance remain unproven. |
| Live staging backup/restore | BLOCKED | No volume backups or schedules were present. |
| Live candidate journey and two-account isolation | NOT RUN | CI browser acceptance passed on an isolated stack; staging browser acceptance remains outstanding. |
| Public v1 | NO-GO | Multiple P0 data, quality, security and recovery gates remain open. |

The project remains suitable for controlled staging work, not public release certification.
