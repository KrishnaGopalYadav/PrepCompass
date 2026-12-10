# PrepCompass — Low-Level Design (LLD)

**Document status:** Canonical implementation design  
**Version:** 1.0  
**Date:** 10 December 2026  
**Parent:** [High-Level Design](HIGH_LEVEL_DESIGN.md)  
**Implementation truth:** See [Implementation Gap Analysis](IMPLEMENTATION_GAP_ANALYSIS.md).

## 1. Design conventions

- PostgreSQL is authoritative for shared, concurrent runtime state.
- Domain modules own business rules; the orchestrator invokes them through explicit contracts.
- Agent output is structured, versioned and evidence-bearing.
- Every long-running task is designed for at-least-once delivery with idempotent effects.
- Candidate identity and tenant scope are resolved by the backend, never trusted from a request body.
- External network calls and model inference occur outside short database transactions.
- Existing tested modules are wrapped and refactored incrementally; do not create duplicate parallel business logic.
- The diagrams below describe target contracts. Existing implementation gaps are explicitly marked in the gap analysis.

## 2. Repository module boundaries

| Logical module | Current repository location / target owner | Responsibility |
|---|---|---|
| API and authentication | backend/app/main.py | Routes, request models, auth, session, dependency injection |
| Database adapter | backend/app/db.py | PostgreSQL/SQLite connection compatibility and bounded psycopg pools |
| Schema migration | backend/app/schema_migrations.py, backend/app/db_migrate.py | Version ledger and ordered schema changes |
| Cache | backend/app/cache.py | Redis JSON cache, TTL, invalidation and fail-open |
| AI provider gateway | backend/app/ai_provider.py | Provider selection, allowlist, fallback and structured generation |
| Exam intelligence | backend/app/exam_intelligence.py | Official source snapshots, notices, review and deadline facts |
| Syllabus intelligence | backend/app/syllabus_intelligence.py, syllabus_source_monitor.py, syllabus_expansion.py, syllabus_catalog.py | Syllabus sources, canonical nodes, change proposals and expansion |
| Source catalog/acquisition | backend/app/resource_catalog.py, source_acquisition.py, source_document_pipeline.py | Source registry, discovery, rights, document ingestion |
| PYQ intelligence | backend/app/pyq_acquisition.py, pyq_intelligence.py, ai_question_classifier.py, document_pipeline.py | Paper discovery, extraction, classification and answer-key mapping |
| Current affairs | backend/app/current_affairs.py, current_affairs_relevance.py, archive_backfill.py | Feed/archive ingestion, tags, editions and relevance |
| Original materials | backend/app/original_materials.py, data/study_materials/manifest.json | First-party module inventory, validation and exam/topic provenance |
| Topic content | backend/app/topic_materials.py, practice_materials.py, base_materials.py | Topic notes and practice generation |
| Knowledge/RAG | backend/app/knowledge_rag.py, semantic_rag.py, rag_evaluation.py | Chunking, indexing, retrieval, optional embeddings and evaluation |
| Planner | backend/app/planner_engine.py | Long-horizon and daily plan generation |
| Candidate learning | backend/app/learning_intelligence.py, diagnostics_engine.py, study_support.py | Mastery, revision, diagnostics and progress proposals |
| Assessment | backend/app/assessment_intelligence.py, exam_content.py | Question/test analytics and mains evaluation |
| Notifications | backend/app/notifications.py | Preferences, inbox, delivery and alerts |
| Recurring worker | backend/app/current_affairs_worker.py | Current sequential scheduled workflow runner |
| Target orchestration | new agent control-plane modules | Registry, durable workflows, task queue, leases, runs and policies |

Keep main.py as the composition/API layer, not the long-term home for every domain rule. New functionality should live in the owning domain module with routes thinly delegating to it.

## 3. API and identity contracts

### 3.1 API conventions

- Prefix candidate and operator APIs with /api.
- Use JSON request/response contracts with explicit Pydantic models.
- Return stable identifiers, timestamps in UTC ISO-8601 and explicit status enums.
- Paginate list APIs and cap page sizes.
- Validate exam IDs, topic IDs, attempt years and stage against canonical catalogues.
- Use 401 for missing/invalid authentication, 403 for insufficient role/scope, 404 for inaccessible or absent resources, 409 for conflicting state transitions, 422 for invalid payloads and 429 for throttling.
- Never expose raw provider credentials, stack traces, private source bytes or another candidate's records.
- Long-running requests return an accepted task/workflow ID; clients poll or subscribe to status rather than waiting for model inference.

### 3.2 Identity and authorization

The authenticated session resolves a server-side user identity. Every candidate repository method accepts the authenticated user ID as a required scope parameter. Admin operations require an explicit role dependency. System jobs use a distinct service principal and declared system scope; they do not impersonate a candidate.

Authorization must be enforced for:
- candidate plan, study log, mock responses, answer evaluations and notifications;
- user-specific current-affairs state and generated editions;
- RAG chunks and retrieval results;
- document uploads and generated exports;
- agent job submission, inspection, cancellation and replay;
- academic review and publication actions.

### 3.3 Candidate API groups

| API group | Representative routes | Notes |
|---|---|---|
| Identity | POST /api/auth/register, POST /api/auth/login, GET /api/auth/me, POST /api/auth/logout | Session-based, revocable |
| Dashboard | GET /api/dashboard | Candidate-scoped aggregate |
| Exams | GET /api/exams/references, GET /api/exams | Canonical references and selectable targets |
| Planner | POST /api/planner/generate, GET /api/planner/overview, GET /api/planner/daily | Deterministic constraints, adaptive proposals |
| Study logs | GET/POST /api/study-sessions | Candidate-owned events |
| Syllabus | GET /api/syllabus and coverage endpoints | Versioned taxonomy and exam scope |
| Materials | GET /api/materials/original and coverage endpoints | Original validated modules |
| Current affairs | GET /api/current-affairs, GET /api/current-affairs/editions | Approved items and user state |
| PYQ | GET /api/pyq, GET /api/pyq/coverage | Only verified/published items in candidate views |
| Assessment | GET/POST /api/assessments and response routes | Blueprint, attempts and scoring |
| Learning | GET /api/learning, revision routes, diagnostics | Evidence-based mastery and due tasks |
| RAG | POST /api/study-assistant/query | Exam/topic-filtered citations |
| Notifications | GET /api/notifications, preference and subscription routes | Consent and channel-aware delivery |
| Operations | /api/admin/agents, /api/admin/workflows, /api/admin/sources, /api/admin/reviews | Target APIs; role protected |

The exact route inventory must be reconciled against main.py and kept in OpenAPI; this table describes stable resource boundaries, not a claim that every target route exists today.

## 4. Database design

### 4.1 Database roles

**PostgreSQL 16**
- authoritative multi-process database for local Compose, staging and hosted operation;
- transactional records and workflow ledger;
- JSONB for variable source/model metadata, not a substitute for relational identity;
- FTS for lexical retrieval where enabled.

**SQLite**
- compatibility and test adapter;
- not used as the shared authoritative database when API and multiple workers run concurrently;
- test both SQL dialects for all business modules.

**Redis 7**
- cache, rate-limit and future ephemeral coordination;
- no irreplaceable candidate or job state;
- cache outage degrades performance, not correctness.

**Object storage**
- filesystem adapter for local operation;
- S3-compatible private storage for hosted files;
- PostgreSQL stores metadata and immutable references.

### 4.2 Core logical entities

| Entity / table family | Key fields | Constraints and purpose |
|---|---|---|
| users | id, email, password_hash, role, created_at | Unique normalized email; candidate/operator identity |
| sessions | id, user_id, token_hash, expires_at, revoked_at | Index token hash; never persist raw session token |
| exam_catalog | exam_id, title, authority, active | Stable canonical exam IDs |
| exam_cycles | exam_id, cycle_year, status, official_source_id | Unique exam/year |
| exam_stages and papers | stage_id, exam_id, paper_code, order | Stable paper structure |
| candidate_exam_targets | user_id, exam_id, attempt_year, priority | Unique user/exam/year |
| planner_profiles | user_id, available_days, hours, rest_day, timezone | One active profile per candidate |
| syllabus_versions | exam_id, version, source_snapshot_id, effective_cycle | Immutable version lineage |
| syllabus_nodes | node_id, version_id, parent_id, title, depth, paper | Hierarchical canonical taxonomy |
| syllabus_crosswalks | source_topic_id, canonical_topic_id, exam_id, confidence | Explainable topic mapping |
| resource_sources | source_id, publisher, url, trust_tier, rights_policy, enabled | Allowlisted source registry |
| source_snapshots | source_id, fetched_at, content_hash, status, object_key | Immutable observation of source |
| documents and document_pages | document_id, hash, rights_status, page_number, text, extraction_status | Page-aware provenance |
| pyq_papers | exam_id, year, stage, paper_code, source_snapshot_id, verification_status | Verified paper identity |
| pyq_questions | paper_id, sequence, text, page, answer_key_version, review_status | Unique question sequence per paper version |
| question_topic_mappings | question_id, topic_id, confidence, classifier_version, status | Multi-topic mapping and evidence |
| current_affairs_items | source_id, external_id, canonical_url, hash, review_status | Deduplicated source item |
| current_affairs_exam_tags | item_id, exam_id, confidence, relevance, status | One item can map to many exams |
| current_affairs_topic_tags | item_id, topic_id, confidence, status | Many-to-many topic relevance |
| learning_assets | asset_id, type, exam scope, version, status, rights/source lineage | Notes, revision sheets and generated assets |
| learning_asset_versions | asset_id, version, content_hash, created_by_agent, evidence_refs | Immutable version history |
| question_bank | question_id, kind, exam, topic, difficulty, review_status | Official PYQ vs original practice distinction |
| test_blueprints and tests | exam, stage, paper, marks, duration, topic distribution, version | Reproducible test construction |
| test_questions and responses | test_id, question_id, user_id, response, score, submitted_at | Candidate attempts and scoring provenance |
| study_sessions | user_id, date, topic, duration, activity | Candidate study log |
| learning_topic_mastery | user_id, exam_id, topic_id, score, evidence_count | Derived, explainable mastery estimate |
| learning_revision_schedule | user_id, exam_id, topic_id, due_date, interval | Spaced revision state |
| notifications | user_id, type, payload, delivery_state | Candidate alerts and delivery history |
| agent_definitions | agent_id, version, input_schema, output_schema, policy | Versioned executable registry |
| workflow_definitions | workflow_id, version, graph_json, policy | Versioned multi-step workflow |
| agent_workflows | workflow_run_id, workflow_id, trigger, scope, status | One orchestration execution |
| agent_jobs | job_id, workflow_run_id, task_type, idempotency_key, status, priority, attempts, available_at, lease_owner, lease_expires_at, heartbeat_at, payload_json, result_json, error_json | Durable task state and deduplication |
| agent_run_steps | run_step_id, workflow_run_id, job_id, agent_id, input_hash, output_ref, status, timings | Agent execution and decision trace |
| outbox_events | event_id, aggregate_type, aggregate_id, event_type, payload, published_at | Transactional event publication |
| approval_records | subject_type, subject_id, decision, reviewer_id, reason, decided_at | Human review audit |
| audit_events | actor, action, scope, entity, timestamp, correlation_id | Security and publication history |

This is the target logical schema. Existing physical tables are distributed across main.py and domain ensure-schema functions; the implementation must converge through ordered migrations rather than assuming all logical tables already exist.

### 4.3 Index and integrity rules

- Unique source identity: source ID plus publisher external ID or canonical URL/hash according to source contract.
- Unique candidate target: user ID + exam ID + attempt year.
- Unique syllabus node identity within a syllabus version.
- Unique question sequence within a verified paper version.
- Unique mapping: question ID + canonical topic ID.
- Unique CA tag: item ID + exam ID; unique item ID + topic ID.
- Unique agent task: idempotency key within its task namespace.
- Index tenant-owned tables by user ID plus common filter/date columns.
- Index source backlogs by status, next attempt and priority.
- Index exam content by exam, stage, topic, year and publication state.
- Foreign-key delete behaviour must be explicit; preserve immutable evidence even when derived content is superseded.
- Use check constraints for statuses, confidence ranges, valid date windows and nonnegative duration/attempt counters.

### 4.4 Migration strategy

The repository currently uses an application migration ledger in schema_migrations with numbered versions. Continue a single ordered migration owner per deployment. A migration must:
1. be forward-only and idempotent where practical;
2. be tested against PostgreSQL and SQLite if both are supported for that path;
3. avoid long locks and destructive column rewrites on production tables;
4. include backfill and rollback/restore strategy;
5. never rely on API startup races to perform conflicting schema mutations;
6. record applied version and timestamp;
7. have a migration integration test against a clean database and an upgrade from the prior schema.

Do not claim Alembic is the active migration mechanism unless the repository adopts it explicitly.

## 5. Durable agent control plane

### 5.1 Required job lifecycle

~~~mermaid
stateDiagram-v2
  [*] --> queued
  queued --> running: worker claims lease
  running --> succeeded: result committed
  running --> retry_wait: transient failure
  retry_wait --> queued: available_at reached
  running --> needs_review: low confidence / approval required
  needs_review --> queued: approved for continuation
  needs_review --> rejected: rejected
  running --> dead_letter: retries exhausted
  queued --> cancelled: operator cancellation
  retry_wait --> cancelled: operator cancellation
  succeeded --> [*]
  rejected --> [*]
  dead_letter --> [*]
  cancelled --> [*]
~~~

### 5.2 Agent job record

Required fields:
- job ID, workflow run ID, parent job ID and correlation ID;
- task type, agent ID/version and contract version;
- idempotency key and deduplication scope;
- priority, scheduled/available time, deadline and timeout;
- status, attempt count, maximum attempts and last attempt;
- lease owner, lease expiry and heartbeat;
- tenant/system scope and requester/trigger;
- input payload or immutable payload reference and input hash;
- output reference/result summary and output hash;
- provider/model/prompt version where used;
- structured error code, retryability and safe error message;
- created, updated, started and completed timestamps.

### 5.3 Claim and concurrency algorithm

For PostgreSQL, workers claim a bounded batch in a short transaction using row locking with SKIP LOCKED semantics:
1. select eligible queued/retry-wait rows whose available_at is due and whose lease is absent/expired;
2. order by priority descending, available_at, created_at;
3. lock selected rows with FOR UPDATE SKIP LOCKED;
4. set status=running, lease_owner, lease_expires_at, heartbeat_at and increment attempt_count;
5. commit before network or model work begins.

The worker renews its lease periodically. If a process dies, a reaper makes expired leases eligible for retry. Completion and side-effect references are committed atomically where possible. A duplicate delivery is harmless because the handler checks the idempotency key and persists a unique side-effect key.

### 5.4 Retry and dead-letter policy

- Retry network timeouts, rate limits and temporary provider failures with exponential backoff plus jitter.
- Respect Retry-After and per-provider concurrency limits.
- Do not retry malformed payloads or policy/rights violations without repair.
- Classify errors as transient, permanent, policy, validation or dependency.
- Enforce max attempts and task deadline.
- Move exhausted jobs to dead-letter state with operator replay/repair capability.
- Never retry a non-idempotent side effect blindly.
- Preserve the original failure and each attempt record.

### 5.5 Transactional outbox

A domain transaction writes the state change and outbox event in the same PostgreSQL transaction. A dispatcher publishes the event and marks it delivered. If the dispatcher crashes after publish but before marking, duplicate delivery is expected and handled by idempotent consumers. The outbox is the reliability boundary; in-process callbacks are not.

### 5.6 Workflow graph

A workflow definition contains versioned steps, dependency edges, input/output mappings, timeout, retry policy and publication gate. Example syllabus-change workflow:
1. source monitor;
2. snapshot acquisition;
3. document extraction;
4. change comparison;
5. canonical topic mapping;
6. impact analysis;
7. content/test update proposals;
8. quality and review gate;
9. publication and re-index;
10. candidate notification and plan recalculation.

A step can be retried independently. A workflow resumes from the last durable successful step; completed side effects are not repeated.

## 6. Agent registry and execution contract

### 6.1 Agent definition

Each registry entry has:
- agent_id, version, display_name and domain;
- description and capability tags;
- handler reference and supported task types;
- JSON schema references for input/output;
- required permissions and source allowlists;
- allowed providers/models and budget limits;
- timeout, concurrency and retry policy;
- dependencies and event triggers;
- publication mode and quality-gate IDs;
- metric definitions and owner.

### 6.2 Execution sequence

~~~mermaid
sequenceDiagram
  participant Trigger
  participant Orchestrator
  participant Registry
  participant Queue
  participant Worker
  participant Agent
  participant Quality
  participant DB
  Trigger->>Orchestrator: event or schedule
  Orchestrator->>Registry: resolve capability/version/policy
  Orchestrator->>DB: persist workflow and task
  Orchestrator->>Queue: enqueue durable job
  Worker->>Queue: claim lease
  Worker->>Agent: execute validated input
  Agent->>DB: read scoped evidence
  Agent-->>Worker: structured result + evidence refs
  Worker->>Quality: validate result
  Quality->>DB: record checks and decision
  alt approved
    Quality->>DB: commit versioned publication
  else review or failure
    Quality->>DB: create review or retry state
  end
  Worker->>Queue: acknowledge durable outcome
~~~

The model is a reasoning component, not a database authority. Domain services validate model output, resolve IDs, verify source evidence and perform authorised writes.

## 7. AI provider gateway

### 7.1 Provider policy

The provider gateway supports:
- Gemini Developer API;
- GroqCloud OpenAI-compatible endpoint;
- local Ollama runtime.

Configuration selects a primary provider and an explicit ordered fallback list. Model names are allowlisted. There is no implicit paid OpenAI fallback. The gateway records provider, model, latency, response status and safe error class without logging secrets or unnecessary raw candidate content.

### 7.2 Generation contract

Input:
- task and schema version;
- explicit system instructions;
- source evidence references and bounded content;
- exam, stage and topic context;
- output token/time budget;
- requested output JSON schema.

Output:
- validated structured JSON;
- source/evidence references;
- confidence or uncertainty fields where meaningful;
- model/provider metadata;
- validation errors if schema or domain checks fail.

All model outputs are untrusted. Parse and validate JSON, verify cited IDs against retrieved evidence, reject unsupported claims and apply deterministic business rules before persistence.

### 7.3 Cost, safety and provider resilience

- Per-task token and time budgets.
- Global and per-provider concurrency caps.
- Quota-aware fallback and circuit breaking.
- Local Ollama as optional offline/private fallback.
- Retry only transient errors.
- No sensitive personal data in prompts unless strictly required and authorised.
- Prompt versions are immutable and recorded with outputs for reproducibility.
- Model/provider changes require a golden-set regression evaluation.

## 8. Retrieval-augmented knowledge service

### 8.1 Indexing flow

1. Select approved and rights-eligible source records.
2. Extract text with page/source references.
3. Chunk by document structure with bounded overlap.
4. Attach exam, stage, topic, source ID, source version, page, rights state and visibility scope.
5. Compute content hash and skip unchanged chunks.
6. Index lexical text in PostgreSQL/SQLite implementation appropriate to backend.
7. Optionally generate local Ollama embeddings and store model/version/dimensions.
8. Publish index status and freshness.

### 8.2 Retrieval flow

1. Authenticate user and resolve allowed scope.
2. Normalise query and selected exam/stage/topic filters.
3. Retrieve lexical candidates from the authoritative index.
4. Optionally retrieve semantic candidates using local embeddings.
5. Merge/rerank with scope, recency, authority and evidence constraints.
6. Assemble a bounded context with chunk IDs and citations.
7. Generate an answer only if evidence is sufficient.
8. Validate every citation against retrieved chunks.
9. If inference or citation validation fails, return source extracts and state the limitation.

Candidate-specific chunks must never leak across users. Global approved material may be shared only under its rights and publication policy.

### 8.3 Retrieval evaluation

Maintain a human-labelled query set and measure precision@k, recall@k, MRR, citation correctness, answer faithfulness, freshness and tenant isolation. A vector database is not a substitute for retrieval evaluation.

## 9. Domain-specific agent contracts

| Agent family | Input | Output | Mandatory validation |
|---|---|---|---|
| Exam calendar | Official snapshots, source policy, exam IDs | Notice/date/eligibility proposal with evidence excerpt | Source host, date evidence, duplicate conflict, confidence, review policy |
| Syllabus | Official syllabus document and prior version | Version diff, canonical topic map and affected nodes | Source provenance, stable topic IDs, hierarchy and reviewer gate |
| Source/material | Source record, rights policy, syllabus coverage gap | Document metadata, extracted pages, original learning draft | Rights, hash, source citations, syllabus alignment and minimum content quality |
| Current affairs | Approved feeds/pages and date window | Deduplicated item, multi-exam tags and edition draft | Publication date, source authority, duplicate check, topic confidence and editorial state |
| PYQ | Official paper/document | Paper metadata, extracted questions, mappings and answer-key links | Paper identity, page provenance, extraction count, no fabricated answer key |
| Assessment | Syllabus, approved evidence, blueprint and PYQ pattern | Original questions, answer key, explanations and paper | Correctness, ambiguity, duplicate, citations, topic distribution, difficulty and pattern |
| Candidate learning | Candidate targets, study logs and scored responses | Mastery estimates, due revisions and plan proposals | Tenant scope, valid evidence, availability constraints and explainability |
| RAG | User query and permitted knowledge scope | Cited answer or source extracts | Citation membership, source rights, freshness and tenant scope |
| Quality/governance | Proposed artifact and evidence graph | Pass/review/reject decision and findings | Independent checks, deterministic constraints and audit record |

## 10. Content versioning and publication

A content artifact moves through:
- discovered;
- acquired;
- extracted;
- classified;
- draft;
- quality_pending;
- needs_review;
- approved;
- published;
- superseded;
- rejected.

Published assets are immutable versions. Corrections create a new version and preserve prior versions and their evidence. The active pointer changes only after publication approval. Candidate screens display the active approved version, not drafts.

Each artifact records:
- stable asset ID and version;
- content hash and format;
- exam/stage/paper/topic mapping;
- source and evidence references;
- authoring agent and model/prompt version;
- quality checks and scores;
- reviewer/approval state;
- created, published and superseded timestamps;
- rights and visibility policy.

## 11. Security and privacy controls

- Enforce role-based API dependencies and tenant-scoped repository methods.
- Use parameterised SQL and validated identifiers.
- Store session token hashes and revoke sessions on logout/administrative action.
- Apply CSRF/origin protections to browser session flows, secure cookies in hosted mode and strict CORS.
- Apply rate limits to authentication, uploads, search and AI generation.
- Validate document type, size, content and redirect destination; scan uploaded files in hosted production.
- Keep system jobs distinct from candidate jobs.
- Include tenant scope in cache keys, retrieval filters and task payloads.
- Keep secrets outside repository and redact them in logs.
- Maintain audit trails for admin reviews, publication, exports and access-control changes.
- Define data retention, deletion and backup encryption before public release.

## 12. Scheduling and workload design

The target scheduler creates due jobs; it does not perform all work inline. Cadences are configuration, not hard-coded truth:
- frequent: notification delivery, urgent event dispatch and queue reaping;
- hourly: source acquisition and classification backlog;
- several times daily: material and practice generation when coverage/evidence justifies it;
- daily: exam/syllabus monitoring, archive coverage, RAG freshness and curriculum gap analysis;
- weekly: exam-specific magazine, trend and quality reports;
- monthly: consolidated magazine, test cycle and coverage audit;
- event-driven: source changes, syllabus updates, candidate submissions and review decisions.

Use source-specific schedules, jitter, quotas and backpressure. Avoid generating content simply because a timer fired when there is no new evidence or meaningful gap.

## 13. Notifications

Notification event sources include:
- approved official exam notice and deadline;
- admit-card/result source confirmation;
- candidate daily/weekly progress;
- due revision and preparation risk;
- new exam-relevant current affairs or learning asset;
- workflow review result where an operator must act.

Persist an in-app notification before attempting delivery. Channel delivery is a separate retryable job. Respect channel consent, opt-out, verified contact and quiet hours. Delivery failure must not erase the notification.

## 14. Observability and operations APIs

Every request, workflow, job and agent run carries a correlation ID. Persist:
- trigger, agent/version, input hash and scope;
- start/end time and duration;
- queue wait, attempt count and lease history;
- provider/model and safe error class;
- evidence references and quality result;
- publication/review decision and side-effect IDs.

The control centre needs:
- queue depth/age and worker heartbeats;
- per-agent last success, failure rate and latency;
- source freshness and source error trends;
- pending review and dead-letter counts;
- content coverage and quality scorecards;
- provider health and budget use;
- database pool, cache and storage health;
- retry, replay, cancellation and audit controls.

## 15. Testing strategy

### Unit tests
- schema validation and agent contracts;
- deterministic classifiers and date parsers;
- rights and source allowlist;
- idempotency and status transitions;
- tenant-scoped repository functions;
- retry/backoff and provider fallback;
- citation and quality validators.

### Integration tests
- clean PostgreSQL migrations and upgrade migrations;
- concurrent job claims with SKIP LOCKED;
- outbox duplicate delivery;
- lease expiry, worker crash and retry;
- provider timeout and quota fallback;
- RAG citation and tenant isolation;
- candidate plan and test workflow end-to-end.

### Browser acceptance
- registration and login;
- exam selection and planner setup;
- populated syllabus/material/current-affairs/PYQ views;
- take test, submit answer and view analytics;
- revision and notifications;
- admin control centre and review queue.

### Release tests
- representative data volume and concurrent candidates;
- load, soak and DB saturation;
- Redis unavailable and recovery;
- worker restart and queue recovery;
- backup restore and staging environment isolation;
- mobile/desktop packaging and update validation.

## 16. Implementation sequence

1. Canonical registry and task contracts.
2. Durable PostgreSQL job ledger, transactional outbox, leases, heartbeat, retry and dead-letter handling.
3. Wrap existing recurring functions as idempotent registered tasks.
4. Workflow graph, dependency scheduling and durable run/step history.
5. Independent academic quality and publication gates.
6. Agent control centre and operational metrics.
7. Expand content, PYQ and assessment coverage using those controls.
8. Adaptive candidate planning and cross-exam intelligence.
9. Load, reliability, security and cross-platform release certification.

The implementation must be incremental. Do not replace stable domain code with speculative agent abstractions.
