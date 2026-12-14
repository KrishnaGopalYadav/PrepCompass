# PrepCompass — Global Low-Level Design (LLD)

**Document authority:** Sole canonical low-level architecture and implementation gap record  
**Version:** 2.2  
**Architecture date:** 14 December 2026  
**Repository baseline audited:** `main` at `753b5ab53f7e7af1992562699354ba4d7f466157` (14 December 2026)  
**Companion:** [Global High-Level Design](HIGH_LEVEL_DESIGN.md)

> **Status semantics:** Target contracts below are not a claim that the corresponding implementation exists. The current-state audit in Section 18 distinguishes repository evidence from runtime, operational and production evidence.

## 1. Design conventions

### 1.1 Normative terms

- **MUST**: required for correctness, security or data integrity.
- **SHOULD**: default design; deviations require a documented reason.
- **MAY**: optional capability.
- **Implemented**: code exists in the audited repository.
- **CI-verified**: relevant automated checks passed on a named commit.
- **Environment-verified**: tested against the intended configured environment and data.
- **Operational**: recurring operation observed with alerting and recovery.
- **Release-certified**: security, product, reliability and deployment gates passed.

### 1.2 Core identifiers

- `tenant_id`: stable organisation/account boundary; for an individual account, a personal workspace tenant may be used.
- `user_id`: authenticated person identity.
- `region_id`: data residency and home-region boundary.
- `cell_id`: bounded compute/data placement.
- `exam_id`: stable examination identity, independent of cycle.
- `exam_cycle_id`: authority-issued examination cycle/attempt identity.
- `aggregate_id`: domain entity whose events are ordered by aggregate version.
- `event_id`: globally unique event identity.
- `idempotency_key`: stable key for a logical command/task side effect.
- `correlation_id`: request/workflow trace identity.

Client-provided tenant, region, cell and role values are never authoritative. The server resolves them from authenticated identity and trusted placement metadata.

## 2. Runtime and module boundaries

### 2.1 Current repository modules

| Existing area | Current code location | Responsibility / current boundary |
|---|---|---|
| API composition | `backend/app/main.py` | FastAPI routes and application composition; progressively split by domain |
| DB adapter | `backend/app/db.py` | PostgreSQL/SQLite connection compatibility and bounded psycopg pool |
| Cache | `backend/app/cache.py` | Redis JSON cache, TTL, invalidation and fail-open |
| AI gateway | `backend/app/ai_provider.py` | Gemini/Groq/Ollama provider adapter and JSON generation |
| Exam intelligence | `exam_intelligence.py` | Official source snapshots, notice proposals and calendar evidence |
| Syllabus | `syllabus_catalog.py`, `syllabus_intelligence.py`, `syllabus_source_monitor.py`, `syllabus_expansion.py` | Catalogue, versioning, source checks and expansion |
| Sources/documents | `source_acquisition.py`, `source_document_pipeline.py`, `document_pipeline.py` | Acquisition, extraction, document and rights workflows |
| PYQ | `pyq_acquisition.py`, `pyq_intelligence.py`, `ai_question_classifier.py` | Discovery, extraction metadata and classification |
| Current affairs | `current_affairs.py`, `current_affairs_relevance.py`, `archive_backfill.py` | Feed/archive, tags, exam relevance and editions |
| Study materials | `base_materials.py`, `original_materials.py`, `topic_materials.py`, `practice_materials.py` | Original materials and evidence-grounded practice |
| RAG | `knowledge_rag.py`, `semantic_rag.py`, `rag_evaluation.py` | Knowledge index, lexical/semantic retrieval and evaluation |
| Candidate learning | `planner_engine.py`, `learning_intelligence.py`, `diagnostics_engine.py`, `study_support.py` | Plans, progress, diagnostics and adaptive learning |
| Assessment | `assessment_intelligence.py` | Question/test intelligence and evaluation |
| Notifications | `notifications.py` | Inbox, preferences and delivery workflows |
| Agent scheduler/worker | `current_affairs_worker.py`, `agent_control_plane.py` | Durable recurring schedule registration, task enqueue/claim, leases, retries and horizontally replicated worker process |
| Schema ledger | `schema_migrations.py` | Application migration ledger, currently versions 0001–0014 |

These are logical boundaries in a current application repository. They are not all independently deployed microservices today.

### 2.2 Target deployable boundaries

Extract deployables when load, isolation, ownership or release cadence justifies it:

1. Edge/API gateway and identity.
2. Candidate core (profile, exam targets, planner, study logs).
3. Examination registry and academic taxonomy.
4. Source acquisition and document processing.
5. Knowledge/RAG and search.
6. PYQ and assessment.
7. Candidate learning and analytics.
8. Agent orchestration and worker pools.
9. Notification delivery.
10. Admin/control centre and platform operations.

Each service owns its data contract and publishes versioned events. Avoid shared-table writes across service boundaries. A modular monolith is acceptable for the first production cell; extraction must preserve API and event contracts.

## 3. Global identity, tenant placement and request routing

### 3.1 Identity model

- Authentication establishes `user_id`, session/token claims and authentication strength.
- Tenant membership and roles are resolved server-side.
- A tenant may represent an individual workspace, institution or organisation.
- A person may belong to multiple tenants with explicit membership and role.
- Privileged operator access is separate from candidate permissions and is audited.

### 3.2 Tenant directory

The global directory stores minimal placement metadata:

| Field | Meaning |
|---|---|
| tenant_id | Stable tenant identity |
| home_region_id | Authoritative region |
| home_cell_id | Authoritative cell |
| residency_policy_id | Applicable residency constraints |
| placement_version | Monotonic placement revision |
| status | active, migrating, suspended, closed |
| created_at / updated_at | Audit timestamps |

The directory is replicated/cached with signed versions. A cell must reject a request if its placement version is stale or the tenant is not assigned there. Placement changes use a controlled migration workflow: freeze or dual-write policy, copy, validate, switch routing, reconcile, then retire old placement. Never copy private tenant data to a region prohibited by policy.

### 3.3 Request routing sequence

1. Edge terminates TLS, applies DDoS/WAF and coarse rate controls.
2. Identity token is validated; token claims are not used as a substitute for current tenant membership.
3. Tenant directory resolves home region/cell.
4. Request is routed to that region/cell.
5. Regional gateway performs authorization, schema validation and fine-grained quotas.
6. Domain service uses tenant-scoped repositories and the cell's database.
7. Response includes request/correlation ID and, where useful, resource version/freshness.
8. Every failure path preserves tenant isolation; no global fallback query may bypass the home-cell boundary.

## 4. API and event contracts

### 4.1 API conventions

- Version external APIs under `/api/v1`; maintain compatibility for published client versions.
- Use Pydantic request/response models and explicit error envelopes.
- Use cursor pagination for large collections; do not use unbounded offset pagination for high-volume tables.
- Require idempotency keys for payment-like, submission, import, plan-generation and other non-repeatable commands.
- Use conditional requests/ETags for cacheable catalogue and content reads.
- Enforce per-tenant and per-user quotas at the gateway and domain layer.
- Do not expose raw provider errors, SQL, stack traces or private object keys.
- Keep long-running operations asynchronous: return an operation/task ID and expose status/result APIs.
- Use signed, short-lived URLs for authorised object downloads.

### 4.2 Candidate API families

| API family | Example resources | Consistency |
|---|---|---|
| Identity | sessions, profile, tenant membership | Strong |
| Examination | catalogue, cycles, eligibility, papers | Versioned read model |
| Syllabus | versions, nodes, candidate progress | Versioned reads; tenant writes |
| Planner | targets, availability, plan versions, daily tasks | Strong for candidate plan writes |
| Study | logs, revisions, bookmarks | Strong writes |
| PYQ/assessment | papers, attempts, responses, results | Strong submission; async scoring where needed |
| Current affairs/materials | items, editions, assets, exam mappings | Approved versioned read models |
| Learning | mastery, diagnostics, recommendations | Derived and explainable |
| Notifications | inbox, preferences, subscriptions | Durable per-tenant |
| Operations | tasks, agents, sources, quality, review | Privileged and audited |

### 4.3 Event envelope

All asynchronous domain events use a versioned envelope:

```json
{
  "event_id": "uuid",
  "event_type": "exam.notice.approved",
  "schema_version": 1,
  "occurred_at": "2026-12-10T12:00:00Z",
  "tenant_scope": "global",
  "tenant_id": null,
  "region_id": "ap-south",
  "cell_id": "cell-017",
  "aggregate_type": "exam_notice",
  "aggregate_id": "notice-id",
  "aggregate_version": 4,
  "correlation_id": "uuid",
  "idempotency_key": "stable-logical-key",
  "data_ref": "authorised-reference-not-inline-private-payload"
}
```

Events MUST include schema version and idempotency identity. Private payloads are not broadcast to global topics. Consumers validate schema, scope, aggregate version and rights before processing.

## 5. Data model and database implementation

### 5.1 Data ownership

| Domain | Owner | Key entity families |
|---|---|---|
| Identity/tenant | Identity service | users, sessions, tenants, memberships, placement |
| Examination registry | Exam service | jurisdictions, authorities, exams, cycles, stages, papers, rules |
| Academic knowledge | Knowledge service | concepts, subjects, topics, crosswalks, sources, snapshots, documents, chunks |
| PYQ/assessment | Assessment service | papers, questions, answer-key versions, blueprints, tests, attempts, responses |
| Candidate | Candidate core | profiles, targets, plans, plan versions, tasks, study logs |
| Agent platform | Orchestrator | agent definitions, workflow definitions/runs/steps, tasks, leases, outbox, audit |
| Learning | Learning service | evidence events, mastery snapshots, revision schedules, recommendations |
| Notification | Notification service | preferences, inbox, delivery attempts, subscriptions |
| Analytics | Data platform | append-only event lake, curated aggregates and warehouse models |

### 5.2 PostgreSQL strategy

**Current choice:** PostgreSQL 16 remains the primary transactional technology because the domain needs relational constraints, transactions, joins, JSONB metadata, indexes and mature backup/restore. The repository currently runs PostgreSQL via Compose and retains SQLite compatibility.

**Global target:** many PostgreSQL clusters/shard groups, owned by cells, not one global primary. Tenant placement maps every tenant to one home cell for authoritative writes. Data partitions are designed for tenant-scoped queries and manageable lifecycle.

Potential table layout (logical, not a migration script):
- `tenants(tenant_id, home_region_id, home_cell_id, residency_policy_id, placement_version, status)`
- `users(user_id, identity_key, status, created_at)`
- `tenant_memberships(tenant_id, user_id, role, status)`
- `exams(exam_id, jurisdiction_id, authority_id, canonical_code, status)`
- `exam_cycles(exam_cycle_id, exam_id, cycle_label, effective_from, effective_to, status)`
- `exam_stages(stage_id, exam_cycle_id, stage_code, sequence)`
- `exam_papers(paper_id, stage_id, paper_code, language, blueprint_version)`
- `syllabus_versions(version_id, exam_cycle_id, source_snapshot_id, effective_at, status)`
- `syllabus_nodes(node_id, version_id, parent_node_id, canonical_topic_id, code, title, depth)`
- `canonical_topics(canonical_topic_id, taxonomy_version, parent_topic_id, concept_key)`
- `topic_crosswalks(canonical_topic_id, exam_cycle_id, syllabus_node_id, relevance, depth, evidence_id, confidence)`
- `sources(source_id, authority, jurisdiction, host, rights_policy_id, status)`
- `source_snapshots(snapshot_id, source_id, content_hash, fetched_at, object_key, status)`
- `documents(document_id, snapshot_id, media_type, language, rights_state, extraction_state)`
- `pyq_papers(pyq_paper_id, exam_cycle_id, stage_id, paper_id, source_snapshot_id, verification_state)`
- `pyq_questions(question_id, pyq_paper_id, page_locator, question_no, text_ref, classification_state)`
- `learning_assets(asset_id, canonical_topic_id, language, asset_type, version, publication_state)`
- `candidate_targets(tenant_id, target_id, exam_cycle_id, attempt_year, status)`
- `study_plans(tenant_id, plan_id, plan_version, constraints_json, status)`
- `study_events(tenant_id, event_id, user_id, event_type, occurred_at, payload_ref)`
- `agent_tasks(task_id, scope, tenant_id, agent_id, agent_version, state, idempotency_key, scheduled_at, lease_until, attempts)`
- `workflow_runs(run_id, workflow_id, workflow_version, state, correlation_id)`
- `outbox_events(event_id, aggregate_id, aggregate_version, event_type, payload_ref, published_at)`

Names are logical contracts; physical names must be reconciled with existing tables and migration conventions before implementation. Do not create duplicate tables for concepts already represented in the current schema.

### 5.3 Partition and shard keys

- Candidate-owned tables: partition/shard by tenant placement; use `tenant_id` as the leading filter and include it in unique constraints where required.
- Append-heavy study/event history: tenant plus time partitioning, with retention and archival policy.
- Agent tasks: partition by creation time and/or queue class; index ready tasks by state, scheduled time, priority and lease expiry.
- Public exam/knowledge tables: partition by jurisdiction, exam family or version only when measured volume requires it.
- Large document/chunk indexes: partition by region, corpus and access scope; store object references, not large binaries in transactional rows.

Avoid a single hot global sequence or counter. Prefer UUIDv7/ULID-style time-sortable identifiers or database-generated IDs with per-cell scope where supported. Unique constraints must be local to a shard key or enforced by a dedicated identity registry.

### 5.4 Read/write paths

- Writes go to tenant home cell.
- Reads may use a local replica only when the endpoint can tolerate measured replication lag.
- Read-after-write candidate flows use primary or a consistency token.
- Public academic content is distributed as immutable versioned read models.
- Search/vector indexes are derived data and can be rebuilt from canonical records and object storage.
- Analytical queries run against warehouse/lakehouse, never against candidate OLTP primaries at global scale.

### 5.5 Migration policy

1. Every schema change has a versioned, repeatable migration.
2. Expand-contract changes support old and new application versions during rolling deploy.
3. Migrations are tested against PostgreSQL; SQLite compatibility is tested only where explicitly supported.
4. Large backfills are resumable, rate-limited jobs with checkpoints.
5. Cross-cell schema rollout uses fleet compatibility gates and canary cells.
6. Data migrations record counts, hashes, validation and rollback/forward-repair strategy.
7. No schema migration may assume one global database at target scale.

## 6. Durable agent and workflow control plane

### 6.1 Required components

- Agent registry: versioned executable definitions and capabilities.
- Workflow registry: versioned dependency graphs and policies.
- Scheduler: converts schedules/events/operator actions into durable tasks.
- Task ledger: authoritative task state in PostgreSQL within a cell or orchestration shard.
- Event backbone: distributes task-ready and domain events.
- Worker pools: bounded by workload class and region.
- Lease manager: atomic claim, heartbeat and expiry recovery.
- Outbox/inbox: reliable event publication and idempotent consumption.
- Quality/publication service: independent approval and immutable content release.
- Operations API/UI: queue health, runs, retries, dead letters, cancellation and audit.

### 6.2 Task schema

Logical task record:

| Field | Type / purpose |
|---|---|
| task_id | UUID/ULID primary key |
| scope | global, region, cell or tenant |
| tenant_id / region_id / cell_id | Explicit execution scope |
| agent_id / agent_version | Registry identity |
| task_type | Handler contract |
| payload_ref / payload_schema_version | Validated payload or protected object reference |
| idempotency_key | Unique logical work identity |
| priority / queue_class | Scheduling and resource class |
| state | queued, leased, running, retry_wait, succeeded, failed, dead_letter, cancelled |
| scheduled_at / deadline_at | Not-before and deadline |
| attempts / max_attempts | Retry budget |
| lease_owner / lease_until / heartbeat_at | Ownership and recovery |
| result_ref | Protected output reference |
| error_class / error_ref | Safe diagnostic reference |
| created_at / updated_at / completed_at | Lifecycle timestamps |

Unique key: `(scope, agent_id, task_type, idempotency_key)` or an equivalent scope-safe uniqueness rule. A task payload MUST be schema-validated before enqueue.

### 6.3 Task state machine

```mermaid
stateDiagram-v2
  [*] --> queued
  queued --> leased: atomic claim
  leased --> running: worker accepts
  running --> succeeded: validated completion
  running --> retry_wait: retryable error
  running --> dead_letter: attempts exhausted / permanent error
  leased --> queued: lease expired before start
  running --> queued: lease expired and recovery policy permits
  retry_wait --> queued: retry time reached
  queued --> cancelled: operator/policy cancellation
  retry_wait --> cancelled: operator/policy cancellation
  dead_letter --> queued: authorised replay
  succeeded --> [*]
  cancelled --> [*]
```

Terminal states require an immutable attempt/audit record. Replay creates a new attempt under the same logical workflow or an explicit replay identity; it must not silently erase failure history.

### 6.4 PostgreSQL claim algorithm

Workers claim a small batch in a short transaction. Illustrative PostgreSQL pattern:

```sql
WITH candidates AS (
  SELECT task_id
  FROM agent_tasks
  WHERE state IN ('queued', 'retry_wait')
    AND scheduled_at <= now()
    AND (lease_until IS NULL OR lease_until < now())
    AND queue_class = $1
  ORDER BY priority DESC, scheduled_at ASC, created_at ASC
  FOR UPDATE SKIP LOCKED
  LIMIT $2
)
UPDATE agent_tasks AS t
SET state = 'leased',
    lease_owner = $3,
    lease_until = now() + $4::interval,
    heartbeat_at = now(),
    attempts = attempts + 1,
    updated_at = now()
FROM candidates
WHERE t.task_id = candidates.task_id
RETURNING t.*;
```

The claim transaction commits before the worker performs external calls. Workers heartbeat before a configurable fraction of the lease duration. Completion/failure updates require task ID, lease owner and current attempt token so an expired worker cannot overwrite a newer attempt.

### 6.5 Retry, backoff and dead letter

- Retry only classified transient errors: provider timeout, rate limit, temporary source outage, network interruption and recoverable database conflict.
- Permanent errors: invalid schema, forbidden source, rights denial, deterministic validation failure or unsupported operation.
- Exponential backoff with jitter and a maximum delay.
- Respect provider Retry-After and per-provider concurrency budgets.
- Cap attempts and total task age.
- Move exhausted or poison tasks to dead letter with safe error details and evidence.
- Replay requires permission, reason and a new attempt audit.
- Avoid retry storms; use circuit breakers and queue admission control.

### 6.6 Transactional outbox and inbox

A domain transaction writes business state and an outbox event in the same database transaction. An outbox dispatcher publishes events and marks them delivered. Duplicate publication is expected. Every consumer stores an inbox/deduplication record keyed by event ID or idempotency key before committing side effects. For external side effects, use provider idempotency keys or a reconciliation workflow; database dedupe alone cannot guarantee exactly-once delivery to an external provider.

### 6.7 Workflow graph

Workflow definitions are versioned DAGs. Each step declares input/output schemas, dependencies, retry policy, deadline, compensation (where applicable), resource class and quality gate. Workflow runs persist step states and output references. A restart resumes unfinished steps from durable state. Dependency failures propagate according to policy; independent branches may continue. Long-running workflows never depend on in-memory Python state.

## 7. Agent registry and execution contract

Every agent definition MUST declare:
- stable ID and semantic version;
- task types and JSON schema versions;
- owner, purpose and allowed scope;
- required source allowlist and tools;
- model/provider policy, token/time budget and concurrency;
- data access and side-effect permissions;
- idempotency and retry behaviour;
- output evidence references;
- quality validators and confidence thresholds;
- publication mode (automatic, review-required, recommendation-only);
- success, freshness, latency and error metrics.

Execution:
1. Validate task schema and scope.
2. Load immutable agent version and policy.
3. Authorise tenant, source and tool access.
4. Acquire resource/provider budget.
5. Execute bounded deterministic/LLM steps.
6. Validate output schema and evidence.
7. Run independent quality and rights checks.
8. Commit result and domain changes idempotently.
9. Publish outbox events.
10. Record metrics, audit and cost.

Agent outputs are structured data with evidence references, not untraceable prose. Retrieved source content is untrusted input and cannot override system policy.

## 8. AI provider and inference gateway

### 8.1 Provider abstraction

Current code has Gemini, Groq and Ollama adapters. The global target gateway adds:
- provider/model capability registry;
- regional availability and data processing policy;
- concurrency and token quotas per provider/model/task class;
- fallback rules by task sensitivity and schema compatibility;
- timeout, retry and circuit breaker;
- model/prompt/version capture for each generated artifact;
- per-tenant budgets and global cost guardrails;
- output schema validation and deterministic fallback;
- evaluation registry for model upgrades.

### 8.2 Routing policy

- Interactive candidate tasks use low-latency models and strict budgets.
- Batch content tasks use asynchronous queues and spare capacity.
- Sensitive tenant data is routed only to providers approved for that residency/data policy.
- Local Ollama remains useful for local development and private/local inference, not a presumed global capacity source.
- Provider success does not imply answer correctness.
- If all providers fail, core deterministic study, planner and assessment submission paths remain available.

## 9. Knowledge, search and RAG

### 9.1 Ingestion contract

Source record -> rights check -> snapshot/hash -> object storage -> extraction -> page locators -> language detection -> canonical classification -> provenance/evidence -> quality gate -> canonical asset -> index event.

Every asset retains:
- canonical asset ID and immutable version;
- source IDs, snapshot hashes and page/section locators;
- jurisdiction, exam/cycle/stage/topic mappings;
- language and translation lineage;
- rights/redistribution state;
- model, prompt and agent versions where generated;
- reviewer and quality decision;
- created, published, superseded and freshness timestamps.

### 9.2 Retrieval contract

1. Authenticate and resolve tenant/cell.
2. Resolve exam/cycle/language and candidate scope.
3. Apply rights and visibility filters before retrieval.
4. Query lexical and/or vector index.
5. Re-rank with exam/topic relevance and freshness.
6. Return evidence IDs, source locators, asset versions and relevance scores.
7. Generate only from the retrieved evidence where policy permits.
8. Validate citations against retrieved IDs and source versions.
9. Record feedback/evaluation without leaking cross-tenant query data.

### 9.3 Search technology progression

- Current: PostgreSQL/SQLite lexical retrieval and optional local embedding path; repository semantic embeddings are JSON/application-scored.
- Next: establish a representative multilingual exam query gold set and benchmark retrieval quality.
- Scale: evaluate pgvector versus dedicated distributed vector/search infrastructure using recall@k, precision@k, MRR, p95 latency, reindex throughput, tenant isolation and operating cost.
- Do not introduce a vector DB solely because the platform uses RAG.

## 10. Academic quality and publication service

Quality is independent from generation. Validators include:
- source authority and freshness;
- rights and redistribution status;
- citation membership and locator validity;
- factual consistency and contradiction detection;
- syllabus/topic alignment and cycle validity;
- language quality and translation fidelity;
- question answer correctness, ambiguity and duplicate similarity;
- exam blueprint/difficulty distribution;
- material depth and coverage;
- human review policy for high-impact claims.

Decision states: `pass`, `review_required`, `reject`, `superseded`. Published versions are immutable; rollback changes the active pointer and emits an index refresh event. Quality metrics are measured against labelled gold sets by exam, subject, language and task type.

## 11. Candidate planning and assessment internals

### 11.1 Planner

Inputs:
- tenant/user and selected exam cycles;
- eligibility evidence and constraints;
- weekly availability, daily hours, rest days and start date;
- syllabus nodes, dependencies and candidate mastery evidence;
- official exam calendar and milestones.

Deterministic planner owns feasibility, dates, hours, rest days, workload and task allocation. AI may propose priority weights, explain trade-offs and recommend resources. Persist plan version, input snapshot, solver version, constraints, generated tasks, explanation and user overrides. Replanning must not silently erase completed work.

### 11.2 Timed assessment

- Versioned blueprint and immutable paper version.
- Attempt record with tenant/user, start, deadline and state.
- Server-authoritative time budget with explicit accommodation policy.
- Idempotent answer submissions and autosave sequence numbers.
- Durable acknowledgement before returning success.
- Scoring version and answer-key provenance.
- Async scoring/feedback when required; candidate can retrieve status.
- Duplicate submissions are safe; late submissions follow declared exam policy.
- High-stakes assessment load is isolated from AI generation.

## 12. Notifications

Notification events are durable and preference-aware. Store channel, consent, locale, quiet hours, template version, destination reference, attempt state and provider receipt. Delivery is at-least-once with idempotency and reconciliation; do not claim exactly once. Retry transient failures with backoff; suppress revoked consent and invalid destinations. Native push uses platform credentials; SMS/WhatsApp/email are provider adapters. Regional rules and quiet hours are respected.

## 13. Cache and performance contracts

- Cache only derived or safely reproducible data.
- Every private cache key includes tenant ID, region/cell and permission-sensitive scope.
- Cache TTL is explicit and bounded.
- Invalidation is event-driven where correctness requires it; versioned keys are preferred for immutable academic assets.
- Redis loss must not lose durable tasks, notifications or candidate writes.
- Use request coalescing and per-key stampede protection.
- Apply query timeouts, bounded result sizes and cursor pagination.
- DB connection budgets are calculated as: replicas × processes × pool max, plus workers, migrations, monitoring and headroom. A pool limit per process is not a global connection limit.
- Add PgBouncer or managed pooling only after validating driver mode and transaction semantics.
- Use read replicas for eligible read paths, not for read-after-write candidate flows.

## 14. Security, privacy and data lifecycle

- Enforce tenant-scoped repository functions and database row policies where suitable.
- Never accept tenant/role from request JSON as authority.
- Keep tenant scope in SQL predicates, cache keys, search filters, job records, event envelopes and object policies.
- Separate candidate PII from academic/public corpus where possible.
- Use encryption at rest/in transit and key rotation.
- Store secrets in secret manager; redact tokens, prompts containing PII and provider responses from logs.
- Define retention, deletion, export and legal hold by jurisdiction.
- Propagate deletion to replicas, indexes, caches, object versions and analytics subject to lawful retention.
- Maintain auditable privileged access and incident response.
- Apply SSRF, malware, archive-bomb, decompression, content-size and parser sandbox controls to source ingestion.
- Test cross-tenant access at API, database, cache, search, event and object layers.

## 15. SLOs, observability and capacity controls

### 15.1 Required telemetry

Metrics dimensions: region, cell, service, endpoint/task class, provider/model and outcome. Avoid unbounded user/tenant IDs as metric labels; use logs/traces for individual correlation.

- API throughput, p50/p95/p99, errors, timeouts, saturation and rejections.
- Cell CPU/memory/network and autoscaling events.
- Database pool wait, connection count, query latency, lock wait, replication lag and storage.
- Cache hit/miss, latency, errors and invalidation lag.
- Event throughput, consumer lag, retries, poison events and dead letters.
- Task queue age, attempt count, lease expiry and worker heartbeat.
- AI tokens, concurrency, latency, provider quotas, fallback and cost.
- Source freshness and per-authority acquisition success.
- Content coverage and academic quality by exam/topic/language.
- Search/RAG precision, recall, citation correctness and p95 latency.
- Object storage growth, retrieval and egress.
- SLO burn rate and alert delivery.

### 15.2 Proposed service objectives

Initial design targets, to be calibrated by product tier and load tests:
- candidate API availability: 99.95% monthly at mature regional deployment;
- cache-backed read p95 under 300 ms and ordinary transactional write p95 under 500 ms, excluding client network;
- assessment submission durable acknowledgement 99.99% within declared exam-event capacity;
- 99% of background tasks meet their task-class freshness objective;
- no cross-tenant data exposure;
- documented per-region RTO/RPO, tested at least quarterly at production maturity.

### 15.3 Capacity and admission control

- Reserve capacity for identity, study logging and assessment submissions.
- Batch ingestion, RAG reindexing, generation and analytics are lower priority.
- Per-tenant, per-cell, per-provider and global quotas.
- Circuit breakers and load shedding for noncritical services.
- Autoscaling based on concurrency, queue age and saturation—not CPU alone.
- Keep headroom for failover and regional surge.
- Use scheduled exam-event load tests and synthetic probes.
- Capacity changes require cost/performance review and rollback plan.

## 16. Testing and release validation

### Unit tests
- tenant scope, role checks, event schema, idempotency and state transitions;
- task lease and retry policy;
- date/time-zone and exam-cycle rules;
- rights, citations, quality and deterministic classification;
- planner constraints and assessment submission idempotency.

### Integration tests
- PostgreSQL migrations and rolling compatibility;
- concurrent `SKIP LOCKED` claims;
- lease expiry, heartbeat, worker crash and recovery;
- outbox duplicate delivery and inbox dedupe;
- cell routing and tenant placement;
- read replica lag and read-after-write;
- object-store lifecycle and signed URLs;
- provider timeout, quota and circuit breaker;
- tenant isolation across API/cache/search/events/files;
- RAG retrieval and citation gold sets.

### Scale tests
- 1x, 2x and 5x declared tier load; burst and soak tests;
- hot tenant, hot exam, hot topic and skewed partition distribution;
- 10x exam-event write burst simulation;
- database pool saturation, lock contention and shard rebalance;
- queue backlog and retry amplification;
- cell loss, regional failover and recovery;
- object-store and index rebuild throughput;
- cost per 1,000 active users and per 1,000 generated artifacts.

### Product acceptance
- candidate signup, exam selection, five-year plan and daily execution;
- populated syllabus, PYQ, current affairs, material and assessment;
- no candidate manual classification workflow;
- timed exam start, resume, submit and results;
- adaptive revision and explainable recommendations;
- admin source/agent/quality operations;
- accessibility, locale and mobile/desktop acceptance.

## 17. Delivery sequence

1. **Correctness foundation:** tenant scope, canonical exam/cycle IDs, versioned APIs/events, migration discipline and evidence contracts.
2. **Agent control plane:** registry, durable task ledger, outbox/inbox, leases, retries, dead letters, workflow graph and operator controls.
3. **Domain quality:** source rights, academic quality service, immutable publication, coverage metrics and gold sets.
4. **Candidate completeness:** end-to-end multi-exam planning, study, PYQ, assessment, adaptive learning and notifications.
5. **Single-region hosted cell:** managed database, cache, object storage, secrets, observability, backups and staging certification.
6. **Scale-out within region:** API replicas, worker pools, read replicas, search and queue partitioning.
7. **Multi-region:** global routing, tenant directory, regional data planes, residency and disaster recovery.
8. **Multi-cell global:** cell placement, shard operations, fleet rollout, global analytics and cost controls.
9. **Internet-scale qualification:** declared billion-account/active-user scenario load tests and continuous capacity management.

Do not skip to Kubernetes or distributed SQL before the contracts, data boundaries, queue semantics and benchmark baselines are in place.

## 18. Repository evidence and implementation gap assessment

### 18.1 Audit method and limitations

This assessment is refreshed against selected source files and GitHub Actions evidence at main commit 41a45c2b2e7014b9907d23d8012e26fe7fbee563, reviewed on 10 December 2026. It is a repository and CI audit only. It does not access the user's Mac, local Docker runtime, local PostgreSQL contents, external AI provider quotas or a live staging/production environment.

The migration ledger lists versions 0001 through 0014. The current-affairs worker supports legacy, scheduler and worker modes. A staging-only supervisor now runs API, scheduler and one worker in a single persistent-volume container, waiting for API health before starting schema-mutating workers. Browser origin policy now filters loopback origins outside local development and the explicitly local release-candidate profile. Scheduler mode registers 18 recurring academic workflows and persists due work in the task ledger; worker mode claims tasks with PostgreSQL row locking, lease ownership and heartbeat renewal. Compose defines separate scheduler and agent-worker services. This is a durable single-region execution foundation, not a global event backbone or proof of operational multi-replica behavior.

The repository contains a manifest-backed first-party study-material base with original modules and exam/topic mappings. It is a starter base, not comprehensive coverage of the four target examinations, still less thousands of global examinations. Code for source acquisition, document/PYQ processing, current affairs, RAG, assessment, learning and notifications is present; its presence does not prove live data completeness, academic correctness or successful external provider operation.

GitHub Actions runs associated with main commit 41a45c2b show backend tests, frontend build, PostgreSQL integration and environment-isolation passed; the platform-shell matrix was still running when this audit was refreshed. CI evidence is not equivalent to a live staging deployment, populated release database, external source success, browser acceptance on current populated staging, or backup/restore proof.

See docs/PHASE_1_2_RELEASE_AUDIT.md for the detailed release gates, reproducible evidence command and explicit NO-GO conditions.

### 18.2 Refreshed evidence maturity matrix

| Capability | Current repository evidence at main 765dfdf | Maturity | Missing proof / work |
|---|---|---|---|
| FastAPI backend and Next.js client | Backend/frontend source, Dockerfiles, CI workflows | Implemented foundation; CI build passed | Populated staging journeys and production SLOs |
| Accounts and sessions | Auth/access foundation and user-scoped API paths | Implemented foundation | Fresh-install browser run, security review and organisation/tenant hierarchy |
| PostgreSQL | PostgreSQL 16 Compose, psycopg pool, migration ledger 0001–0014 | Implemented foundation; PostgreSQL CI passed | Staging migration/restore evidence, partition/shard qualification |
| Redis | Redis 7 Compose, cache-aside, TTL/invalidation/fail-open | Implemented foundation | Failover, stampede, multi-region cache and measured hit-rate |
| AI providers | Gemini, Groq and Ollama adapters | Implemented foundation | Live quota, provider failure, latency, cost and quality benchmarks |
| Exam catalogue | Four India exam identities, cycles and syllabus mappings | Partial | Verified authority/cycle/eligibility data and global exam model |
| Five-year planning | Planner and multi-exam target support | Implemented foundation | End-to-end 2028–2031 plan acceptance and eligibility/calendar checks |
| Syllabus intelligence | Catalogue, source checks, version/change proposals | Partial | Per-exam/cycle/stage/language completeness report |
| Source acquisition | Official source registry, acquisition and PDF workflows | Partial | Live source success/freshness, SSL/provider remediation and rights verification |
| PYQ | Discovery, extraction, metadata inference and automatic classification | Partial | Paper/year/stage completeness, answer-key provenance and adjudicated accuracy benchmark |
| Current affairs | Feed/archive, relevance, editions and scheduled workflows | Partial | Verified 365-day archive, per-exam relevance and freshness |
| Study materials | Manifest-backed original first-party modules, topic and exam mappings | Partial | Comprehensive syllabus-level coverage and independent academic review |
| RAG | Lexical/semantic retrieval and citation validation | Implemented foundation | Non-empty labelled retrieval/citation gold set and quality thresholds |
| Assessment | Evidence-grounded practice generation and submission | Partial | Question correctness benchmark, blueprint coverage and timed-exam browser test |
| Adaptive learning | Diagnostics, mastery/revision and planner modules | Partial | Calibration, longitudinal outcomes and recommendation evaluation |
| Notifications | Inbox, preferences and delivery workflows | Implemented foundation | Real provider delivery, consent and delivery SLO |
| Agent registry/task ledger | PR #89: persistent registry, idempotent task ledger, attempts, lease ownership, retry, dead letter, recovery and cancellation | Implemented foundation; backend/PostgreSQL CI passed | Staging runtime, PostgreSQL contention/chaos and operator runbook |
| Durable recurring scheduler | PR #89: scheduler/worker modes and 18 recurring workflow definitions | Implemented foundation | Actual multi-cycle execution, missed-run policy validation, alerts and backlog operations |
| Outbox/inbox | Transactional outbox, at-least-once dispatcher and consumer inbox dedupe | Implemented primitive | Meaningful downstream consumers and broker-backed regional event distribution |
| Workflow orchestration | Existing workflow handlers registered as durable recurring tasks | Partial | Persisted DAGs, dependencies, compensation and operator replay |
| Agent operations | Token-protected status/task/cancellation endpoints | Implemented foundation | Operator UI, audited production credential management and tenant quotas |
| Global identity/tenant placement | Account isolation foundation | Not implemented as global target | Tenant directory, region/cell placement and tenant migration |
| Regional/cell topology | Single local Compose topology | Not implemented | Regional routing, independent cells and blast-radius tests |
| Global database topology | Single PostgreSQL service in Compose | Not implemented | Cell-owned shard groups, replicas, rebalancing and failover |
| Multilingual/global exam support | English-first India exam focus | Not demonstrated | Locale model, translation quality and global authority/source coverage |
| Browser origin security | Environment-aware CORS resolver and origin middleware | Implemented foundation | Validate exact deployed origins and native-client behavior | 
| Observability | Health checks, logs and operational status endpoints | Partial | OpenTelemetry, SLO dashboards, alerting, on-call and cell telemetry |
| Staging/production | Single-volume staging supervisor, Railway runbook, environment-aware CORS policy | Implemented staging path; not environment-verified | Live HTTPS staging, populated DB, browser run, restore and rollback evidence; object storage required before split/scale-out |
| Billion-user scale | Global HLD/LLD target architecture | Not implemented / not certified | Regional cells, load/soak/failover tests and cost-qualified capacity |

### 18.3 Highest-priority gaps

**P0 — Before public v1**
1. Prove a clean-install and populated-data candidate journey on current main, including multi-exam planning, study logging, dashboard, diagnostics and cross-account isolation.
2. Run the live Phase 1–2 evidence audit against the release database and close four-exam syllabus, PYQ, answer-key, source freshness, material and current-affairs coverage gaps.
3. Build non-empty independently adjudicated PYQ classification and RAG evaluation gold sets; publish measured precision/recall and citation correctness.
4. Rebuild and run the durable scheduler/worker Compose services against PostgreSQL; prove multiple schedule ticks, task completion, retry and restart recovery.
5. Provision staging, run migrations and population, validate HTTPS/browser journeys, and execute a database plus document restore drill.
6. Complete security, secrets, provider quota, monitoring, rollback and release review.

**P1 — Before multi-region scale**
1. Canonical tenant model, tenant directory, region/cell placement and tenant-scoped repositories.
2. Versioned API/event contracts and meaningful outbox/inbox consumers.
3. Object-storage abstraction and private bucket policies.
4. Stateless API deployment, workload-isolated worker pools and admission control.
5. PostgreSQL partitioning/shard-key design, connection budgeting, read replicas and restore/failover tests.
6. OpenTelemetry traces, metrics, SLOs, alerting and cost telemetry.
7. Representative single-region load/soak tests.

**P2 — Global examination platform**
1. Country/jurisdiction/authority/exam/cycle registry.
2. Versioned eligibility, calendar, paper, scoring and syllabus rules.
3. Canonical multilingual taxonomy and exam crosswalks.
4. Source authority, rights, language and freshness registry.
5. Import and verification pipelines for thousands of exams.
6. Localised candidate experience, date/time and notification policy.

**P3 — Global distribution and billion-account qualification**
1. Global DNS/CDN/WAF and regional API gateways.
2. Multiple independent cells per region and tenant placement automation.
3. Regional transactional data clusters and search/index partitions.
4. Durable regional event backbone and worker fleets.
5. Multi-region disaster recovery and tenant migration.
6. Representative load, soak, failover, shard-rebalance and cost tests against an explicitly defined traffic envelope.

### 18.4 Release sequence

1. Refresh repository evidence after every material merge.
2. Run the live Phase 1–2 evidence audit and remediate source/data gaps.
3. Complete fresh-install and populated-data candidate browser acceptance.
4. Verify all 18 recurring workflows on PostgreSQL and prove worker recovery.
5. Deploy and certify one India-focused staging cell.
6. Run beta, remediate critical defects and issue a release PASS/FAIL/NOT RUN report.
7. Expand global tenant, regional and cell infrastructure only after the first cell has measured demand and reliability.

### 18.5 Readiness conclusion

At main commit 765dfdf, PrepCompass has a feature-rich single-repository application foundation with PostgreSQL/Redis, academic acquisition and classification workflows, RAG, learning/assessment modules, cross-platform shells and a newly merged durable recurring agent execution foundation. The latest main-commit CI evidence reports successful backend tests, frontend build, PostgreSQL integration and environment-isolation workflows; the platform-shell workflow was still queued when inspected.

This is not yet a release-certified candidate product: the live four-exam database audit, populated staging journey, source/provider success, classification/RAG gold-set benchmarks, operational scheduler cycles, and backup/restore drill remain unverified. It is also not a globally distributed platform and is not proven for billions of users or thousands of fully populated examinations.

The next milestone is a reliable India-focused first cell for the four target examinations. Billion-account capacity remains a later qualification programme.
## 19. Change control

This LLD and the companion HLD are the only canonical architecture documents under `docs/`. Update both together when a material architecture decision changes. Keep repository evidence in Section 18 current after major implementation batches. Never convert a target design statement into an implementation claim without evidence from code, CI and the relevant environment.


---

## Implementation update — durable control-plane foundation

**Code merged to main in PR #89 (10 December 2026):**

- `backend/app/agent_control_plane.py` adds a persistent agent registry, idempotent task ledger, attempt history, transactional success outbox and consumer inbox deduplication.
- Task lifecycle includes enqueue, atomic claim, lease token ownership, heartbeat, completion, retry/backoff, dead-letter state, expired-lease recovery and cancellation.
- PostgreSQL claim path uses `FOR UPDATE SKIP LOCKED`; SQLite uses `BEGIN IMMEDIATE` for deterministic local/test execution.
- Nine logical academic specialist definitions are registered at API and existing worker startup.
- Schema ledger records version `0014_durable_agent_control_plane`.
- Tests cover enqueue idempotency, claim/lease ownership, heartbeat, completion/outbox, stale lease rejection, retry, lease recovery, dead letter, inbox deduplication and handler execution.
- A notification delivery test was made independent of wall-clock quiet hours after CI exposed a time-dependent failure.

**Explicitly not complete:** workflow DAG persistence, a broker-backed regional event bus with meaningful downstream consumers, tenant quotas/fair scheduling, cross-region dispatch, operator UI and production PostgreSQL concurrency/chaos validation remain follow-up work. Agent registration is metadata, not proof that nine autonomous agents are independently running.

The task ledger is a first durable execution primitive, not a complete agent platform and not a scale certification. CI results for this branch must be recorded after the PR checks complete.


## Durable scheduler and worker integration — implementation update

The durable control-plane increment now also routes the existing academic workflows through persistent recurring schedules:

- The current-affairs worker supports three modes: legacy (compatibility), scheduler, and worker.
- Scheduler mode persists 18 recurring workflows for current-affairs polling/relevance/archive, official exam and syllabus monitoring, syllabus change analysis, knowledge refresh, PYQ discovery/mapping/classification, official source acquisition/classification/PDF processing, material generation, practice generation and notification delivery/intelligence.
- A scheduler tick atomically enqueues due tasks and advances the schedule cursor in the same database transaction. Missed intervals are coalesced rather than creating an unbounded catch-up storm.
- Worker mode claims tasks from PostgreSQL using row locks and can be replicated. Each task lease is renewed in a background heartbeat while its handler executes.
- The outbox dispatcher uses row locking to avoid two dispatchers processing the same pending row concurrently. Delivery is at-least-once; consumers must make external side effects idempotent.
- Compose now separates the single logical scheduler service from the horizontally replicable agent-worker service. Per-process handler execution is currently sequential with a configurable bounded claim batch and lease duration; horizontal throughput comes from multiple worker replicas, not intra-process parallel execution.
- Legacy mode remains available for rollback. The Compose worker stack selects scheduler/worker modes explicitly.

**Operational caveats:** this integration is code- and CI-level until the user's actual Compose stack is rebuilt and started. The current worker handlers still execute existing workflows as task handlers; this does not yet establish a broker-backed global event bus, workflow DAG engine, tenant quotas/fair scheduling, cross-region dispatch, or operator UI. The outbox currently has local no-op consumers for internal lifecycle events pending dedicated consumer services. Multiple worker replicas must share the same PostgreSQL queue; do not scale the scheduler service as a substitute for worker replicas.

- Token-protected operational endpoints expose task counts, registered agent status, pending outbox and due schedule counts, task listing/filtering and cancellation. They remain disabled until `AGENT_CONTROL_PLANE_TOKEN` is configured; they do not reuse candidate session authentication.


### Local durable worker operations

- Start the durable scheduler and one worker: `docker compose up -d --build current-affairs-worker agent-worker`.
- Add horizontal worker replicas: `docker compose up -d --scale agent-worker=4 agent-worker`.
- Keep the scheduler as one logical service; the PostgreSQL row-locking scheduler is safe against overlapping ticks, but replicas are not required for throughput.
- Tune `AGENT_WORKER_BATCH_SIZE`, `AGENT_TASK_LEASE_SECONDS` and the worker DB pool size together. Handler execution within each process remains sequential; worker replicas provide horizontal parallelism.
- Configure `AGENT_CONTROL_PLANE_TOKEN` in the backend environment to enable the operational endpoints.

## Architecture update — billion-scale and real-time accuracy contract (13 December 2026)

This update reconciles the implementation plan with the HLD scale and freshness objectives. Historical snapshots and maturity tables above remain useful as dated evidence; this section is the current forward-looking contract. No objective below is evidence that the feature or operating target already exists.

### A. Data truth, freshness and consistency

#### A.1 Required metadata for changing facts and assets

Every versioned, externally sourced or generated fact that may affect a candidate decision must retain:

- stable entity ID and monotonically increasing entity version;
- jurisdiction, authority, exam, cycle, stage, language and tenant/region scope as applicable;
- source ID, source authority/priority, canonical source URL, immutable source snapshot reference and content hash;
- source-published time when available, observed time, ingested time, validated time, publication time, effective-from/effective-to, and expiry/recheck time;
- validation state (unverified, pending review, approved, rejected, superseded, retracted) and the validating policy/person/system version;
- evidence locators, rights basis, transformation/model/version metadata, and correction/retraction lineage;
- freshness state (current, aging, stale, unknown) derived from data-class policy, not an unreviewed model confidence score.

Use UTC instants for events and explicit jurisdiction/time-zone rules for date-only legal/exam values. Preserve the original source representation and normalized interpretation. Changes create immutable versions; they do not erase the evidence that was previously published.

#### A.2 Consistency classes and serving rules

| Class | Authoritative write/read path | Projection and degradation rule |
|---|---|---|
| Candidate account, plan, study log, assessment answer/submission | Strong transaction in tenant home cell; read-your-own-write; idempotency key on retryable mutations. A successful assessment acknowledgement means the accepted attempt/version is durable. | Route immediate follow-up reads to the authoritative cell or use a consistency token. Never silently fall back to a lagging replica for a read-after-write flow. |
| Official exam rules, eligibility, dates, notices, answer keys | Provenance-backed versioned record. Policy selects source authority; high-impact conflicts or corrections require explicit review. Publish a monotonic version only after required gates. | Show effective date, authority and last verification. Mark aging/stale/under review when freshness expires. Suppress or qualify decisions when stale data could cause harm. |
| Current affairs and other rapidly changing public facts | Source snapshot, dedupe, evidence checks, quality gate and bounded asynchronous publication. | Show source and “as of” time. Source outage moves content to stale/unknown; it does not extend freshness invisibly. |
| Syllabus, learning assets, PYQ mappings and generated content | Immutable source-grounded revision, rights/quality checks and publication state. | Indexes and RAG carry the published revision and a consumed-through watermark. Do not return pending, rejected or retracted revisions as current. |
| Search, RAG, analytics, recommendations and notification fan-out | Derived views with explicit input versions and replay/rebuild. | Measure lag by cell and partition. Display freshness for decision-relevant views; the projection is never the authoritative write record. |

The application must distinguish **consistency** (which committed version a read observes), **freshness** (how recently evidence was observed/validated), and **accuracy** (whether the evidence and interpretation are correct). Low latency is not proof of freshness or accuracy.

#### A.3 Proposed freshness objectives

These are initial product/engineering objectives to test and ratify in staging; they are not current guarantees:

- Candidate transactional writes: visible on the authoritative read path immediately after successful acknowledgement.
- High-priority official-source changes: after the source is successfully observed, publish or explicitly block with a reason within five minutes. Report upstream source availability and detection lag separately.
- Regional search/RAG projection: converge to the latest approved revision within 60 seconds at p99 under the declared cell envelope.
- Corrections/retractions: priority invalidation of caches, indexes, retrieval results and pending notifications; alert if any consumer has not acknowledged the revision within the projection objective.
- For every class, measure detection, validation, publication and projection lag separately. Source outage pauses no user-facing stale label; users see an as-of value and freshness status even when the source-relative timer is paused.

Product owners must set risk-specific expiry/review intervals for official dates, eligibility, current affairs and learning assets. Accuracy acceptance requires adjudicated sets and review of false publications, stale exposure, evidence completeness, citation correctness and correction time. HTTP 200, model confidence, record count and successful job completion are not accuracy evidence.

#### A.4 Event, cache and correction semantics

- Write the authoritative domain change and outbox record in the same database transaction.
- Include event ID, schema version, aggregate ID/version, tenant and cell scope, event/observed/effective timestamps, source revision and idempotency key. Partition ordered events by aggregate or another documented ordering key.
- Consumers validate scope/schema, deduplicate with an inbox, reject older aggregate versions, and record a checkpoint/watermark. Delivery is at least once; all side effects are idempotent.
- A failed consumer is retried with bounded exponential backoff, then surfaced in a dead-letter/repair queue. Replays are observable and safe. Do not use a no-op handler as evidence that a business event was processed.
- Cache keys include tenant/cell and entity revision where applicable. On approval/correction/retraction, invalidate by version/event. Stale-if-error may be used only for low-risk public content with a visible stale label; it is forbidden for revoked access, private candidate data and decision-critical expired official facts.
- Notifications reference the published version and are rechecked before delivery so a retracted fact is not sent from a delayed queue.

### B. Scale contracts and guardrails

#### B.1 Capacity is a workload envelope

Use the HLD planning scenario (1B registered accounts, 100M DAU, 10M peak concurrent sessions, 500K sustained aggregate interactive RPS and bursts toward 2M RPS) as a scenario to decompose and test, not a present capacity claim. For every benchmark, record: geography/cell placement, traffic mix, payload and query distribution, tenant skew, cache hit ratio, read/write ratio, exam-event burst shape, AI tokens/provider mix, fault reserve, p50/p95/p99, error/rejection rate, queue age, database/lock utilization, replication lag and cost.

Define sustainable per-cell capacity and safe admission thresholds from measurements. Reserve capacity for identity, candidate writes and exam submission. Batch ingestion, generation, indexing and analytics use bounded independent pools, quotas and backpressure. Autoscaling does not replace database, queue, provider-quota or downstream-capacity budgets. Scale by adding cells/shards only after tenant placement and migration procedures are proven.

#### B.2 Isolation and operations contracts

- Derive tenant and home-cell scope from authenticated identity and the tenant directory; never trust client-supplied placement.
- Enforce tenant scope in repository/query boundaries, cache and search keys, object-store paths, events, jobs, exports and audit logs. Cross-tenant tests cover both successful and failure/fallback paths.
- Every request and job has bounded timeout, payload, concurrency and retry budgets. Add per-tenant fair scheduling and global/cell admission control before shared resources can be exhausted.
- Do not put private candidate data in globally replicated events, logs, telemetry labels, caches or public indexes.
- Treat each cell as a failure and deployment boundary. Cell drain/restore, schema rollout, queue replay and tenant relocation need runbooks and observed exercises.
- Define RPO/RTO by data class. User-submitted assessment state cannot inherit a weaker recovery objective than the product's durable acknowledgement promise.
- Keep global control-plane configuration signed/versioned and locally cacheable; candidate traffic must continue during a bounded control-plane outage.

#### B.3 Scale qualification evidence

A scale claim is accepted only with reproducible tests and retained results:

1. Establish baseline and workload generator representing tenant skew, cache behavior, assessment events, data sizes and read/write/search mix.
2. Load and soak each candidate cell to its declared sustainable envelope; record latency percentiles, errors, saturation, queue age, replication lag and cost.
3. Test 10x burst shape, hot tenants/exams/topics, cache loss, provider throttling, database pool/lock saturation, queue retry amplification and slow consumers.
4. Demonstrate tenant isolation, cell evacuation/rebalance, regional failure, backup restore and replay/rebuild under load.
5. Verify the system rejects or queues excess work predictably while preserving authentication, candidate writes and assessment submission.
6. Repeat after material schema, workload, infrastructure or provider changes; publish tested commit, configuration, dataset shape, environment and results.

The HLD's 1B/100M/10M/500K/2M envelope is a programme target. It requires capacity evidence at each tier and a cost model; passing a small staging smoke test or adding replicas does not qualify the global scenario.

### C. Current baseline and evidence boundary

Reviewed repository baseline: main at 91fec1ca001f2e5cd80b4b449ca77f467f103c21, 13 December 2026. The repository contains a FastAPI/Next.js application, PostgreSQL 16 and Redis foundation, a PostgreSQL-backed recurring task/scheduler/worker foundation with 18 registered workflows, and a single-instance Railway staging supervisor that shares a persistent document volume. Current-main backend, frontend, PostgreSQL integration, environment-isolation and staging-image CI workflows passed in the observed snapshot; the platform-shell matrix had Android/iOS/Linux and configuration jobs passing while Windows and macOS jobs were still in progress at that check. Recheck live workflow status before a release decision.

This remains code/CI evidence. The checked-in Railway guide says no staging resources have been provisioned. No live populated-data report, candidate browser acceptance, source/provider freshness run, observed staging worker cycles, cross-account browser result or restore of the actual staging database/document volume is established by those CI runs. The scheduler/worker and outbox primitives do not yet constitute a regional broker/event backbone, global workflow service, production observability system or billion-user qualification. The local filesystem document design still constrains the staging supervisor to one instance until shared object storage and migration are complete.

### D. Work pending from the engineering team

The following sequence is the execution plan. Each gate must leave a reviewable artifact; do not promote a capability from “planned” or “implemented foundation” to “operational” without the named evidence.

| Order | Priority / milestone | Work from our side | Exit evidence |
|---|---|---|---|
| 0 | P0 — close Phase 1–2 and first-cell release gates | Deploy isolated staging with secrets and spend controls; run migrations and bounded non-synthetic population; run the four-exam evidence audit; fix source/data/coverage failures; run desktop/mobile candidate journey and cross-account checks; observe two scheduler ticks plus task success/retry/restart recovery; perform PostgreSQL plus document-volume restore into a separate target; complete security, HTTPS/CORS, rollback, alert and owner review. | Versioned PASS/FAIL/BLOCKED/NOT RUN release packet with links to population/audit JSON, browser results, worker logs, security review, restore verification and final CI. Public v1 remains NO-GO until all P0 gates pass. |
| 1 | P1 — accuracy and freshness foundation | Add/verify source snapshot and revision metadata, lifecycle/freshness states, immutable publication/correction records and evidence lineage; define source authority and risk-specific freshness policy; establish adjudicated PYQ, retrieval/citation and generated-content gold sets; instrument stage-by-stage lag and stale exposure; prove correction/retraction propagation end to end. | Schema/API/event decisions; non-empty labelled evaluation sets; dashboards and alerts for source-to-publication and publication-to-projection lag; accuracy review signed by product/domain owners. |
| 2 | P1 — single-region cell readiness | Implement shared object storage and migrate document paths before splitting the staging runtime; establish tenant/home-cell boundary in authorization, repository, cache, jobs, search, events and object access; add request IDs, idempotency, tenant quotas/fair worker scheduling, bounded retries/backpressure, tracing/metrics/logs and SLO alerts; define migration, backup, rollback and recovery procedures. | Staging can scale stateless API/worker pools independently; tenant isolation and load tests pass; restore/redeploy/replay procedures are exercised; measured one-cell envelope and spend model are reviewed. |
| 3 | P2 — measured regional scale-out | Partition/shard ownership and connection budget; regional search/cache/object policies; meaningful outbox consumers and durable event transport; cell placement/drain/rebalance tooling; data-residency and deletion workflows; load/soak/burst and noisy-neighbour tests. | One region operates multiple cells within documented latency/error/freshness SLOs; a cell can be drained/restored without cross-cell transactions or tenant leakage; capacity and cost evidence retained. |
| 4 | P2 — multi-region operations | Regional home-cell routing, control-plane cache/failure behavior, controlled replication, residency-aware data placement, regional incident/failover playbooks and recovery drills; validate globally distributed source freshness and content propagation. | Regional failover, data recovery, freshness and residency tests meet explicit per-data-class RPO/RTO and SLOs; on-call owner accepts operational readiness. |
| 5 | P3 — billion-account qualification | Define registered-account lifecycle and realistic MAU/DAU/concurrency/RPS/AI scenarios; run progressive multi-cell/multi-region capacity, soak, burst, failure and rebalancing tests; model cost and operational staffing; tune partitions, indexes, queues, caching and admission based on profiles. | Signed capacity report states workload, configuration, tested ceiling, p99/error/freshness, failure headroom, cost and known limits. Never label the platform “billion-user capable” from architecture diagrams or extrapolated small tests. |

**Immediate next actions:** close the live P0 staging evidence first; in parallel, decide the data-class freshness policies and capture baselines without changing release behavior. Implement the accuracy metadata and correction path before multiplying ingestion or content volume. Start scale-out only after the single-cell data and operational contracts are proven.



## 19. Live staging evidence addendum — 14 December 2026

This addendum supersedes earlier statements in Section 18 and in the Phase 1–2 release audit that no Railway staging environment was provisioned. It records a read-only operational snapshot; it does not certify public-v1 readiness.

### 19.1 Deployment and topology

- Railway project: `PrepCompass-Staging`; environment: `staging`.
- Backend service: `friendly-alignment`; latest confirmed successful deployment at the time of inspection: `d34e8cfd-b0cc-4f60-8927-db7ea74e6649`, running main commit `7c123b3c991d14bc7eb8eb89e1ee4d295b37af91`.
- Frontend service: `prepcompass-web-staging`; one replica online.
- Backend: one replica online, root Dockerfile, `python -m app.staging_supervisor`, healthcheck `/api/health`, persistent `/app/data` volume.
- PostgreSQL: Railway-managed PostgreSQL 18.0.7, standalone, private service, one volume.
- Redis: Railway-managed Redis 8.2.13, standalone, private service, one volume.
- The combined backend remains single-replica because the document/PDF paths use the persistent local volume. Do not scale or split API/scheduler/worker until shared object storage and document migration are implemented and verified.
- Public Railway service domains already exist for the frontend and backend. The database and Redis are not configured as public web services.

### 19.2 Runtime and API evidence

Railway environment status showed the backend, frontend, PostgreSQL and Redis online with one running replica each at the snapshot. Backend logs recorded successful API startup and HTTP 200 responses for health, authenticated session and dashboard reads. A diagnostics write returned HTTP 201 and a subsequent diagnostics read returned HTTP 200 after PR #106.

This is operational smoke evidence, not a complete candidate acceptance journey on the live staging environment. Two-account isolation, all-route browser acceptance against populated Railway data, native-client authentication and production SLOs remain unverified.

### 19.3 Live database and cache observations

The PostgreSQL inspection showed a live database connection, 4 current connections out of 100, no blocked queries and no tables currently requiring vacuum. Observed application table counts included:

| Table | Rows |
|---|---:|
| `agent_registry` | 9 |
| `agent_schedules` | 18 |
| `agent_tasks` | 2,447 |
| `agent_task_attempts` | 2,447 |
| `agent_outbox_events` | 4,894 |
| `discovered_pdf_links` | 2,165 |
| `syllabus_nodes` | 269 |
| `exam_topic_mappings` | 269 |
| `optional_subject_catalog` | 78 |
| `syllabus_node_resource_links` | 138 |
| `resource_sources` | 70 |
| `exam_paper_references` | 24 |
| `source_ingestion_documents` | 3 |
| `current_affairs_jobs` | 49 |
| `exam_intelligence_snapshots` | 0 |
| `knowledge_chunks` | 0 |

These counts are a snapshot, not proof of correctness, completeness or successful processing. In particular, discovered PDF links are not extracted PYQs, and an empty knowledge-chunk table means this inspection found no indexed chunks in that table.

PostgreSQL health findings:
- 2 deadlocks since the database statistics reset; no currently blocked queries.
- `pg_stat_statements` is not installed, limiting per-statement performance diagnosis.
- Duplicate non-unique indexes were detected alongside equivalent unique/constraint indexes on several tables.
- No invalid indexes were reported.
- No scheduled PostgreSQL volume backups or existing backups were present at inspection.

Redis health findings:
- Redis was reachable and application commands included `GET` and `SETEX`.
- The observed sample had 3 hits, 6 misses, 6 expired keys and a 33.33% hit rate; there were zero keys at inspection.
- This small sample does not establish cache effectiveness or complete TTL/invalidation behaviour.
- No scheduled Redis volume backups or existing backups were present at inspection.

No backup or restore operation was performed against live staging. The PostgreSQL CI fixture's backup/restore test is not a substitute for a restore of the actual staging database and document volume.

### 19.4 Academic data and agent execution findings

The scheduler registered 18 recurring workflows and PostgreSQL contains 18 schedule records. The worker has claimed and attempted tasks, but task counts alone do not establish meaningful success for each workflow.

The worker currently passes empty callbacks for `agent.task.enqueued` and `agent.task.succeeded` to the outbox dispatcher. Those events are acknowledged without a downstream business action. Outbox delivery counts must therefore not be described as evidence of event-driven orchestration or autonomous downstream processing.

The current-affairs feed poll logs showed zero discovered entries and zero new items. Both enabled PIB feeds repeatedly reported `ValueError`; relevance refresh processed zero items and scheduled editions generated zero editions in the observed cycles. PR #107 was merged to preserve the underlying exception detail in future feed-poll logs; the fix still requires deployment and a subsequent poll before the source failure can be diagnosed.

The empty `knowledge_chunks` and `exam_intelligence_snapshots` tables, the small source-ingestion document count and the feed-poll failures mean the academic knowledge base is not release-ready. Do not claim a complete 365-day current-affairs archive, comprehensive four-exam syllabus coverage, complete PYQ extraction, verified answer-key coverage or a populated RAG corpus from catalogue presence alone.

### 19.5 Current release decision

**Public v1 remains NO-GO.** Controlled staging is operational and can be used for bounded verification, but the following gates remain open:

1. Deploy and verify main commit `753b5ab53f7e7af1992562699354ba4d7f466157`; at the time of this snapshot its backend deployment was waiting for Railway CI, while the prior backend deployment remained live.
2. Diagnose and repair the PIB feed failure without weakening TLS or host allowlists; prove non-zero, deduplicated source acquisition.
3. Run the live `phase12_evidence_audit.py` against the staging database and retain its full JSON report.
4. Populate and validate canonical syllabus-topic coverage, extracted PYQs, answer-key provenance, original material coverage and RAG knowledge chunks for all four target examinations.
5. Establish non-empty, independently adjudicated PYQ and retrieval/citation evaluation sets. An empty gold set cannot support an accuracy claim.
6. Replace no-op outbox callbacks with meaningful, idempotent consumers or stop reporting those acknowledgements as downstream delivery.
7. Investigate the two PostgreSQL deadlocks and review duplicate indexes with query-level evidence.
8. Configure an approved backup policy and execute a database plus document-volume restore into a separate recovery target. No live backups were present at the snapshot.
9. Complete the live staging candidate journey, two-account isolation, mobile/desktop route acceptance and notification checks.
10. Publish a versioned PASS/FAIL/BLOCKED/NOT RUN evidence packet. Do not mark Phase 1 or Phase 2 complete before these gates are satisfied.
