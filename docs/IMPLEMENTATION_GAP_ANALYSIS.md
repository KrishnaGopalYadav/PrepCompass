# PrepCompass — Implementation Gap Analysis

**Document status:** Repository evidence snapshot  
**Version:** 1.0  
**Audit date:** 10 December 2026  
**Audited branch:** main  
**Audited commit:** 3e758454adb655de95ee29e547498fe9bb8352a5  
**Reference:** [HLD](HIGH_LEVEL_DESIGN.md) · [LLD](LOW_LEVEL_DESIGN.md)

## 1. Executive assessment

PrepCompass has a substantial working foundation: a FastAPI/Next.js application, PostgreSQL runtime path, Redis cache, bounded PostgreSQL connection pools, candidate authentication and exam planning, source and document pipelines, PYQ classification, current-affairs workflows, exam-notice monitoring, original study materials, RAG, assessments, adaptive learning, notifications, and recurring worker automation.

However, the target product described by the HLD is not yet complete. The largest architectural gap is the **durable agent control plane**. The current background worker is a single sequential scheduler that calls specialist functions at configured intervals. It is not a central orchestrator with a versioned registry, durable distributed queue, workflow dependency graph, leased tasks, heartbeat/recovery, transactional outbox, dead-letter operations and unified quality gate.

The product therefore sits between a feature-rich academic application foundation and the target autonomous academic operating system. Code presence and CI success are not proof of populated staging data, reliable recurring execution or release readiness.

### Overall status

| Dimension | Evidence-based status | Assessment |
|---|---|---|
| Candidate application | Implemented foundations | Several candidate routes and workflows exist; full screen/data acceptance still required |
| Multi-exam domain | Partial to substantial foundation | Exam IDs, syllabus mappings and candidate targets exist; complete verified coverage not demonstrated |
| Five-year planning | Implemented foundation | API validates a five-year window; quality of every generated multi-exam plan needs end-to-end evidence |
| PostgreSQL | Implemented runtime foundation | Docker Compose defaults to PostgreSQL 16; SQLite compatibility remains; module parity needs ongoing testing |
| Redis | Implemented cache foundation | Redis 7 and fail-open cache exist; not a durable queue |
| AI provider gateway | Implemented foundation | Gemini, Groq and Ollama allowlist/fallback; provider quotas and runtime success are environment-dependent |
| Source acquisition | Implemented workflows | Allowlisted source acquisition and document pipelines exist; source success/freshness is not certified |
| PYQ automation | Partial | Discovery/extraction/classification exist; official-paper completeness, answer-key coverage and gold-set accuracy need evidence |
| Current affairs | Partial | Feed/archive, tags, editions and review states exist; archive coverage and approval completeness need real DB evidence |
| Syllabus intelligence | Partial | Versioning/source monitoring/change proposals exist; comprehensive verified syllabus coverage not proven |
| Original study materials | Partial | Manifest and first-party modules exist; 18 seed modules after the forest-soils and history additions are not comprehensive syllabus coverage |
| RAG | Implemented foundation | Lexical retrieval and optional Ollama embeddings exist; retrieval quality and full PostgreSQL parity need evaluation |
| Assessment | Partial | Question/test and evaluation modules exist; full mock quality and exam-pattern validation need gold-set evidence |
| Adaptive learning | Partial | Mastery/revision/proposals exist; limited evidence base and user outcomes need validation |
| Notifications | Implemented foundation | In-app and channel workflows exist; external SMS/WhatsApp/push delivery depends on credentials and providers |
| Agent orchestration | Not complete | Sequential scheduler exists; durable central orchestrator and job control plane are target work |
| Academic quality plane | Partial | Local review states/checks exist; unified independent quality gates and evaluation registry are incomplete |
| Admin control centre | Partial / not certified | Review and intelligence screens exist; complete agent operations console is not demonstrated |
| Staging deployment | Not verified by repository audit | Deployment configuration/docs exist; live staging service, populated release DB and recurring cycles not proven |
| Production scale/reliability | Not certified | Architecture guidance exists; load, failover, saturation and recovery evidence required |

## 2. Evidence reviewed

Repository snapshot: main at 3e758454adb655de95ee29e547498fe9bb8352a5 (10 December 2026).

Reviewed:
- Docker Compose service definitions;
- backend modules including main.py, db.py, cache.py, ai_provider.py, current_affairs_worker.py, current_affairs.py, exam_intelligence.py, syllabus modules, resource catalog, document/PYQ pipelines, knowledge_rag.py, semantic_rag.py, learning_intelligence.py, assessment_intelligence.py and notifications.py;
- schema_migrations.py;
- original study-material manifest and modules;
- frontend route inventory;
- agentic academic operations and scalability architecture documentation;
- recent GitHub Actions and merged PR history.

This is a code/repository audit, not a live connection to the user's Mac, local PostgreSQL database or staging environment.

## 3. What exists today

### 3.1 Application and client surfaces

The repository contains a Next.js 14 / React 18 frontend with routes for:
- dashboard/home;
- login;
- planner, daily planner, roadmap and task details;
- syllabus and study materials;
- current affairs;
- PYQ library, coverage and review;
- assessments;
- diagnostics and learning;
- exam intelligence;
- study assistant;
- resources, study log, notifications and settings.

A Capacitor mobile wrapper and Tauri desktop shell are present. Their presence does not prove signed installable builds, store submission, native notification integration, update signing or end-to-end device acceptance.

Backend APIs and candidate authentication are present. The API composition module is large and should progressively delegate to bounded domain services. Browser acceptance and frontend builds have passed in prior CI, but route existence does not establish populated content for every candidate scenario.

### 3.2 Database and infrastructure

- Docker Compose provisions PostgreSQL 16, Redis 7, API, frontend and current-affairs worker.
- The DB adapter supports SQLite compatibility and bounded psycopg pooling for PostgreSQL.
- Redis cache supports namespaced JSON values, TTL, invalidation and fail-open behaviour.
- Health output exposes cache and pool status.
- The application migration ledger lists versions 0001 through 0013.
- PostgreSQL integration tests and environment-isolation workflows exist.

Not proven:
- every feature's SQL path has complete PostgreSQL parity;
- a separate release/staging database is actually created and populated;
- production backup/PITR and failover are configured;
- representative load, connection saturation and cache recovery pass;
- database contents meet academic coverage requirements.

### 3.3 AI providers

The provider adapter supports Gemini Developer API, GroqCloud and Ollama, with an explicit model allowlist and configured fallback order. This matches the free/local inference requirement.

Remaining:
- provider quotas, latency and fallback must be observed in the actual runtime;
- model/prompt versions need to be tied to every generated artifact;
- task budgets and per-provider concurrency limits need central enforcement;
- quality must be measured independently of provider success.

### 3.4 Academic intelligence

**Exam intelligence:** official source snapshots, hash/change detection, notice proposals, evidence excerpts, confidence and review states exist. Candidate deadline alerts query approved notices. This is not yet a complete autonomous exam-calendar agent with durable orchestration and guaranteed source coverage.

**Syllabus:** catalogue, source monitoring, change proposal and topic mapping modules exist. A verified catalogue and topic mappings are a foundation, not proof of exhaustive syllabus coverage for every exam cycle.

**Current affairs:** feed polling, archive backfill, deduplication, exam/topic tags, editions, candidate read/revision state and review states exist. Some mappings are deterministic and scheduled. The quality and completeness of a full-year archive depend on source availability, provider operation and approval throughput.

**PYQ:** source discovery, PDF/document extraction, metadata classification and topic classification exist. The repository distinguishes pending review and candidate-facing approved questions. A source link or extracted PDF is not the same as a verified, question-level mapped PYQ. Answer-key provenance and year/paper coverage still need quantitative evidence.

**Study materials:** the original materials manifest, validation and RAG integration exist. The initial seed library includes original modules across GS and IFoS/specialist domains, including history and forest soils additions. It is not a comprehensive syllabus library. The evidence audit explicitly marks coverage as non-comprehensive.

**RAG:** knowledge chunks, scoped retrieval, citation payloads, lexical FTS and optional Ollama embeddings exist. Semantic vectors are stored as JSON and similarity is calculated in application code; pgvector is not established as a deployed requirement. Retrieval gold-set scores and citation correctness need measured acceptance.

**Assessment and learning:** question/test intelligence, mains evaluation, analytics, mastery estimates and revision schedules exist. These are foundations; comprehensive question quality, calibration, mastery validity and outcome lift need benchmarks.

## 4. Main architectural gaps

### P0 — Required before calling the platform continuously agentic

1. **Durable job ledger and queue**
   - Durable task records and unique idempotency keys.
   - Priority, schedule, tenant/system scope and structured payload/result.
   - Atomic PostgreSQL claim with SKIP LOCKED.
   - Lease, heartbeat and expired-lease recovery.
   - Retry/backoff, max attempts, dead-letter and operator replay.
   - Crash and duplicate-delivery tests.

2. **Central agent registry and policy**
   - Stable agent IDs and versions.
   - Input/output JSON schemas and task handler registration.
   - Permission, source, model, timeout, token and concurrency budgets.
   - Trigger policy, publication mode and quality gates.

3. **Workflow orchestration**
   - Versioned dependency graphs and durable run/step history.
   - Resume after restart and independently retry failed steps.
   - Transactional outbox for domain events.
   - Cancellation, timeout and dependency-failure propagation.

4. **Unified quality and publication plane**
   - Claim/citation validation, source authority, rights, syllabus alignment, duplicate checks and question correctness.
   - Explicit pass/review/reject decisions.
   - Immutable published versions and rollback.
   - Golden datasets and quality thresholds.

5. **Operational control centre**
   - Agent health, run history, queue age, retries, dead letters and source freshness.
   - Content coverage and quality by exam/topic.
   - Provider health, model usage and failure reasons.
   - Review queue and safe replay controls.

### P1 — Academic completeness and correctness

- Complete official syllabus coverage and version crosswalks for every supported examination.
- Expand original study material by topic, with depth, examples, diagrams, reports, answer frameworks, references and revision.
- Establish source-by-source archive coverage and rights status for current affairs.
- Verify PYQ paper/year/stage completeness, extraction accuracy, question mapping and official answer-key coverage.
- Build question gold sets and evaluate factual correctness, ambiguity, duplicates, difficulty and pattern distribution.
- Measure RAG retrieval and citation quality on exam-specific benchmark questions.
- Ensure every candidate screen has meaningful loading, error, empty and populated states, with no fake or misleading content.

### P2 — Candidate personalisation

- Evidence-based diagnostics and topic mastery with calibrated confidence.
- Five-year multi-exam planner acceptance using realistic availability, eligibility and official calendar constraints.
- Adaptive plan changes with explainable reasons and candidate override.
- Spaced repetition and weak-area practice validated against subsequent performance.
- Interview preparation and advanced mains evaluation after rubric benchmarks.

### P3 — Platform readiness

- Staging deployment with a real populated PostgreSQL dataset and retained evidence report.
- Separate environments and credentials; disable synthetic data in release.
- Object storage adapter and private bucket policy for hosted operation.
- Load/soak tests, DB pool saturation, cache outage and worker crash/recovery drills.
- Backup/PITR restore proof, alerting and operational ownership.
- Mobile/desktop signed builds, updater verification and native notification integrations.
- Security review, rate limits, audit, retention and deletion procedures.

## 5. Current worker versus target orchestrator

| Capability | Current state | Target state |
|---|---|---|
| Scheduling | One sequential process with per-task intervals | Scheduler emits durable tasks |
| Agent identity | Functions/workflows named by code | Versioned registry with contracts |
| Job state | Per-workflow job history and domain status | Central task ledger and workflow run graph |
| Concurrency | Sequential execution in one worker | Bounded independent worker pools |
| Claiming | Scheduler invokes functions directly | Atomic leased claims and SKIP LOCKED |
| Crash recovery | Restart and idempotent paths for some tasks | Lease expiry, heartbeat and resume |
| Retry | Workflow-specific retry or next interval | Policy-driven retry/backoff/dead-letter |
| Dependencies | Hard-coded call sequence | Explicit persisted dependency graph |
| Idempotency | Some ingestion paths are idempotent | Required stable key for every task and side effect |
| Quality | Local validators and review states | Independent cross-domain quality service and release gates |
| Observability | Logs and per-job history | Correlated workflow/step/agent metrics and control centre |
| Resource budgets | Provider configuration and local limits | Central provider/task/user budgets and concurrency |

## 6. Product maturity by evidence level

Use these definitions consistently:
- **Implemented:** code and tests exist.
- **CI-verified:** relevant automated checks pass on a named commit.
- **Environment-verified:** the target environment was exercised with real configuration and data.
- **Operational:** recurring runs are observed over time with successful outcomes, alerting and recovery.
- **Release-certified:** product acceptance, security, reliability, backup/restore and deployment gates pass.

A feature may be implemented and CI-verified without being environment-verified or operational.

### Verified repository/CI evidence

At audit time:
- main commit is 3e758454adb655de95ee29e547498fe9bb8352a5;
- PR #86, which adds the history seed module and agentic academic operations design, was merged at 3e758454? No. Its squash merge commit is 3e758454adb655de95ee29e547498fe9bb8352a5;
- PR #83 scalability blueprint is merged;
- PR #82 Redis/cache and PostgreSQL pooling foundation is merged;
- previous CI included backend tests, PostgreSQL integration, browser acceptance, frontend build and environment isolation.

CI proves code-level checks on a commit. It does not prove staging population, actual provider availability, source success rates, candidate screen completeness or recurring worker operation.

## 7. Prioritised implementation plan

### Workstream 1 — Agent control plane
1. Define agent registry and task schemas.
2. Add PostgreSQL job/workflow/run/step/outbox tables.
3. Implement atomic claims, leases, heartbeat, retry, dead-letter and replay.
4. Wrap existing source, exam, syllabus, PYQ, CA, material, RAG and assessment functions as registered handlers.
5. Add workflow dependency graph and restart recovery.
6. Add concurrency, crash, duplicate-delivery and failure tests.

### Workstream 2 — Academic quality and content
1. Establish official source and rights inventory.
2. Generate per-exam syllabus coverage matrix.
3. Expand original material by canonical topic and validate depth/provenance.
4. Establish PYQ paper/question/answer-key coverage matrix.
5. Create question and retrieval gold sets.
6. Add quality gates and immutable publication/rollback.

### Workstream 3 — Candidate product completeness
1. Test each frontend route with real candidate and admin personas.
2. Remove empty screens caused by missing wiring or missing data.
3. Ensure all exam filters and cross-exam relevance work.
4. Validate planner and adaptive learning end-to-end.
5. Validate notifications and consent-controlled delivery.

### Workstream 4 — Staging and reliability
1. Create isolated staging database, Redis namespace, object root and AI credentials.
2. Run migrations and release database population.
3. Retain and inspect the population/evidence audit report.
4. Run source acquisition and classification cycles; inspect failures and coverage.
5. Run worker restart, queue recovery, backup restore and load tests.
6. Certify mobile/desktop builds and release process.

## 8. Staging evidence checklist

Do not mark staging operational until these artifacts exist:
- deployed commit SHA and environment manifest;
- migration ledger and database snapshot;
- release database population JSON report;
- per-exam syllabus/material/PYQ/current-affairs coverage reports;
- source-by-source success/failure and last-success timestamps;
- provider status and sample validated generations;
- worker run history over multiple cycles;
- queue recovery and dead-letter drill;
- candidate end-to-end browser test report;
- tenant-isolation and security test report;
- backup restore evidence;
- latency, throughput and resource baseline.

## 9. Audit limitations

This report inspects repository source, documentation, commit history and GitHub Actions evidence. It does not access the user's local Mac, Docker containers, local database, private provider quota state or a live staging environment. Any statement about those environments requires fresh runtime evidence. This gap analysis should be refreshed after major implementation batches and before every release candidate.
