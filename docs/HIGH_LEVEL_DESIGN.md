# PrepCompass — Global High-Level Design (HLD)

**Document authority:** Sole canonical high-level architecture  
**Version:** 2.1  
**Architecture date:** 13 December 2026  
**Repository baseline reviewed:** `main` at `91fec1ca001f2e5cd80b4b449ca77f467f103c21` (13 December 2026)  
**Target:** A globally distributed, multi-tenant, agentic examination and learning platform designed to evolve toward billions of registered users and thousands of examinations.

> **Important distinction:** This is a target architecture and engineering plan, not a claim that the current repository or deployment can serve billions of users today. Capacity is achieved only after staged implementation, benchmark evidence, operational controls and production certification.

## 1. Executive summary

PrepCompass is a global academic operating platform. It combines candidate preparation experiences, a configurable examination domain, a shared evidence-grounded knowledge platform, specialist AI workflows, assessment and adaptive learning, and a globally operated application platform.

The platform must support:
- billions of registered identities as a long-term ambition, with active-user and concurrency envelopes explicitly measured rather than conflated with registration count;
- thousands of examinations, institutions, examination authorities, cycles and syllabus versions across countries;
- multilingual content, locale-aware calendars, eligibility rules, currencies, time zones and regional policy;
- shared academic knowledge with exam-specific mapping, depth, assessment and candidate relevance;
- private candidate data isolated by tenant and, where required, country/region;
- autonomous source monitoring, acquisition, classification, original material production, question generation, quality validation and notification;
- web, Android, iOS/iPadOS and desktop clients backed by stable APIs;
- local-first development and progressively deployed regional cloud infrastructure.

The architecture uses a **global control plane plus regional data planes and independently scalable application cells**. It starts with the current modular FastAPI application and PostgreSQL/Redis foundation, then decomposes only the high-load or high-isolation domains into independently deployable services. This avoids premature microservice complexity while preventing the current local Compose topology from becoming the assumed global topology.

## 2. Product and architecture principles

1. **Global by design, deployed progressively.** Every durable record has an explicit tenant, region, lifecycle and ownership model. Initial deployment remains small; global cells are added as measured demand grows.
2. **Candidate effort is for learning, not data administration.** Candidates select exams, set preferences and log work. Internal agents classify and maintain academic data; human review handles uncertainty and high-impact exceptions.
3. **One canonical knowledge graph, many examination views.** Shared concepts are reused; each examination retains its own syllabus mapping, paper pattern, depth, source authority and relevance.
4. **Evidence before publication.** Important facts, dates, answer keys and learning assets retain provenance, rights, version, confidence and validation state.
5. **Autonomy with bounded authority.** Agents have versioned contracts, scoped permissions, budgets, idempotency and independent quality gates. They cannot deploy code or change production security policy autonomously.
6. **Cell isolation and blast-radius control.** A regional cell can be throttled, drained, restored or isolated without taking down unrelated cells.
7. **Tenant isolation everywhere.** Identity, APIs, database access, caches, retrieval, jobs, files, analytics and exports enforce tenant and region boundaries.
8. **Async for expensive and non-interactive work.** Acquisition, extraction, indexing, AI generation, analytics and notifications are durable workflows, not synchronous request chains.
9. **Strong consistency where it matters; eventual consistency where safe.** Candidate account and transactional state is authoritative in its home region. Public academic indexes and derived analytics can replicate asynchronously with explicit freshness.
10. **Quality is measured, not inferred from volume.** More documents, agents or generated questions do not imply correctness or syllabus coverage.
11. **Portable technology choices.** Prefer open standards, containerised workloads, SQL, object storage interfaces, event schemas and provider adapters; avoid binding the domain model to one cloud vendor.
12. **Local-first remains a supported developer mode.** The local profile is intentionally a single-node convenience topology, not a production scale blueprint.

## 3. Scale envelope and capacity assumptions

### 3.1 User-count semantics

The phrase “billions of users” is ambiguous unless we separate:
- registered accounts over the life of the platform;
- monthly active users (MAU);
- daily active users (DAU);
- peak concurrent sessions;
- peak requests per second (RPS);
- concurrent examinations, timed tests and AI generations.

Registration count is mostly a storage, identity, lifecycle and analytics problem. Peak active concurrency and workload mix determine compute, database and network capacity.

### 3.2 Planning envelope (not a forecast or current capacity claim)

Use this envelope for architecture and test planning. Recalibrate from observed product telemetry and cost models before procurement.

| Dimension | Initial global planning envelope | Engineering implication |
|---|---:|---|
| Registered accounts | 1 billion+ | Partitioned identity/account metadata, lifecycle and privacy workflows |
| DAU scenario | 100 million | Regional cells, aggressive caching, asynchronous fan-out |
| Peak concurrent sessions scenario | 10 million | Stateless horizontally scaled APIs, regional admission control |
| Interactive API load scenario | 500,000 RPS sustained aggregate; burst test toward 2 million RPS | Edge caching, cell routing, workload isolation and capacity headroom |
| Exam catalogue | 10,000+ active and historical examination definitions | Configurable metadata, versioning, import pipelines and search |
| Languages/locales | 100+ over time | Locale-aware content, search, dates, formatting and evaluation |
| AI workload | Independently budgeted by task class | Queue-based inference, provider quotas, model routing and batch windows |
| Academic documents | Multi-petabyte eventual archive is possible | Object storage, lifecycle tiers, immutable metadata and content-addressed deduplication |

These numbers are scenario inputs, not a guarantee that a particular number of servers or database nodes is sufficient. RPS must be decomposed into cacheable reads, transactional writes, search, assessment submissions, streaming events and AI tasks. AI capacity must be modelled in tokens/second, context size, queue age and provider quotas.

### 3.3 Capacity methodology

For every release tier, calculate:
- average and peak active sessions per region/cell;
- read/write ratio and p50/p95/p99 latency by endpoint class;
- request fan-out and cache hit rate;
- database transactions, connection demand, hot keys and storage growth;
- event throughput, queue lag and retry amplification;
- documents/pages ingested and indexed per hour;
- model tokens, concurrency, latency, failure and cost per task type;
- network egress, object storage and CDN hit ratio.

Capacity is accepted only through load, soak, failover and cost tests using representative traffic and data distributions.

## 4. Global system architecture

### 4.1 Global context

```mermaid
flowchart TB
  CLIENT[Web / Android / iOS / iPadOS / Desktop] --> EDGE[Global DNS, CDN, WAF, DDoS and API Edge]
  EDGE --> ROUTER[Global Traffic and Cell Router]
  ROUTER --> APAC[Asia-Pacific Regional Plane]
  ROUTER --> EU[Europe Regional Plane]
  ROUTER --> AMER[Americas Regional Plane]
  ROUTER --> OTHER[Additional Regions]
  subgraph CONTROL[Global Control Plane]
    ID[Identity Federation and Tenant Directory]
    EXAM[Global Exam and Taxonomy Registry]
    AGENT[Agent Registry and Policy]
    SCHEMA[Schema and Event Registry]
    RELEASE[Release and Fleet Management]
  end
  APAC --> CONTROL
  EU --> CONTROL
  AMER --> CONTROL
  subgraph REGION[Regional Data Plane — repeated per region]
    GW[Regional API Gateway]
    CELLS[Independent Application Cells]
    EVENTS[Regional Event Backbone]
    SEARCH[Regional Search and Retrieval]
    OBJ[Regional Object Storage]
    OBS[Regional Observability]
    GW --> CELLS
    CELLS --> EVENTS
    CELLS --> SEARCH
    CELLS --> OBJ
  end
  APAC --> REGION
  EU --> REGION
  AMER --> REGION
```

The global control plane manages configuration and fleet coordination. Regional data planes serve candidate traffic and process region-scoped data. The global control plane must not become a synchronous dependency for every candidate request; signed, versioned configuration is cached regionally and remains usable during temporary control-plane disruption.

### 4.2 Regional cell architecture

Each region contains multiple independent cells. A cell is a bounded deployment and data-isolation unit with:
- stateless API replicas;
- domain service replicas or modular application workers;
- dedicated bounded worker pools by workload class;
- regional cache;
- cell-owned transactional database shard/cluster or tenant partition;
- event topics/partitions;
- object-storage namespace;
- search/index partition;
- metrics, logs, traces and audit streams.

A cell has explicit capacity limits and admission control. New tenants are placed into cells by a placement service using residency, latency, capacity and isolation requirements. A tenant has a stable home region and cell for authoritative writes unless a controlled migration changes placement.

### 4.3 Cell isolation

- No global cross-cell transaction is required for normal candidate operations.
- Candidate writes are routed to the home cell.
- Public academic content is versioned centrally and replicated to regional read models.
- Cross-cell operations use events, sagas and idempotent consumers, not distributed database transactions.
- One cell can be throttled, drained, rolled back or restored independently.
- Large institutional tenants may receive dedicated cells.
- Noisy-neighbour limits apply to API, search, AI and background workloads.

## 5. Domain and examination architecture

### 5.1 Global examination model

Examinations are configuration, not hard-coded product branches. The hierarchy is:

```text
Global Registry
  └── Country / Jurisdiction
      └── Authority / Institution
          └── Examination Family
              └── Examination Definition
                  └── Cycle / Attempt Year
                      ├── Stages and Papers
                      ├── Eligibility and Rules
                      ├── Syllabus Versions and Nodes
                      ├── Calendar and Deadlines
                      ├── Question / PYQ Sources
                      ├── Assessment Blueprints
                      ├── Language and Locale
                      └── Evidence and Publication History
```

Each definition includes authority, jurisdiction, locale, official source registry, cycle dates, eligibility, stages, papers, scoring rules, optional-subject rules, syllabus hierarchy, blueprint and effective dates. Rules are versioned and bound to the cycle they govern.

### 5.2 Canonical academic graph

Canonical concepts, subjects and topics are globally reusable identifiers. Examination-specific crosswalks describe:
- inclusion/exclusion;
- syllabus node and paper;
- depth and expected cognitive level;
- stage and question style;
- source authority and effective cycle;
- confidence, evidence and reviewer decision.

A current-affairs item or knowledge asset can be mapped to many examinations without duplicating its canonical content. Regional or jurisdiction-specific facts remain scoped to their authoritative context.

### 5.3 Multilingual and localisation model

- Store canonical language-independent concept identity separately from language-specific content.
- Every translation has language, locale, version, source and quality status.
- Preserve original text and legal/official terminology where translation could change meaning.
- Support Unicode, locale-specific search analyzers, transliteration and script-aware tokenisation.
- Dates are stored as UTC instants or date-only values with an explicit jurisdiction/time zone; never infer a time zone from the server.
- Eligibility, age, fees and legal rules are cycle-specific and authority-backed.

## 6. Candidate and learning architecture

Candidate profile, identity, study history, plans, submissions and private notes are tenant-scoped. A candidate can select multiple examinations and attempt years up to five years ahead, subject to official eligibility and cycle data.

Planning is a constraint solver:
- availability, study days, hours and rest days are hard constraints;
- syllabus dependencies and examination dates are explicit inputs;
- deterministic scheduling owns dates, capacity and task allocation;
- AI recommends priorities, explanations and learning interventions;
- candidate edits and overrides are preserved with an audit trail.

Assessment submissions are idempotent and durable. A timed test uses a server-authoritative attempt state, versioned paper, autosave and safe resume. Large examination events receive dedicated admission control and write-optimised ingestion paths. Result calculation is asynchronous when scoring is expensive, but submission acknowledgement is durable.

## 7. Agentic academic intelligence

### 7.1 Logical model

The agent platform is a distributed workload, not a fleet of permanently running LLM personalities. It comprises:
- global agent registry and policy catalogue;
- regional orchestrators and durable workflow ledgers;
- task/event queues with leases, heartbeats, retry and dead-letter handling;
- independently scaled workers by task class;
- provider/model gateway with quotas and routing;
- evidence, quality and rights services;
- publication/versioning service;
- operational control centre.

The existing 118-role catalogue is a logical capability taxonomy. It must not translate into 118 always-on model processes.

### 7.2 Agent capability groups

1. Global coordination, workflow planning and agent memory.
2. Examination discovery, eligibility, calendar and official notices.
3. Syllabus acquisition, versioning, crosswalk and coverage.
4. Source discovery, rights-aware acquisition and extraction.
5. Original study material and subject-specialist generation.
6. Current-affairs verification, deduplication and exam mapping.
7. PYQ paper discovery, extraction, classification and answer-key provenance.
8. Assessment blueprinting, question generation and evaluation.
9. Candidate diagnostics, planning, mastery and spaced revision.
10. Knowledge ingestion, retrieval, citations and freshness.
11. Independent academic quality, rights and publication governance.
12. Platform operations, security, reliability and cost control.

### 7.3 Workload classes

| Class | Examples | Execution policy |
|---|---|---|
| Interactive | Candidate plan preview, short answer feedback | Low latency, strict timeout, reserved capacity |
| Transactional | Login, study log, test submission | Strong consistency, bounded synchronous work |
| Near-real-time | Official notice alerts, candidate progress updates | Durable events, priority queues |
| Batch academic | Archive ingestion, classification, embeddings | Elastic workers, backpressure and retry |
| Generative | Notes, questions, magazine drafts | Quota-aware async jobs, quality gate |
| Analytical | Trend analysis, aggregate readiness | Warehouse/lakehouse jobs, isolated compute |

No batch or generative task may exhaust the capacity reserved for authentication, study logging or assessment submission.

### 7.4 Publication policy

- Deterministic, low-risk metadata may auto-publish after validation.
- High-confidence academic mappings can auto-publish only after calibrated gold-set thresholds are met.
- Generated learning assets require independent citation, factuality, syllabus, duplicate and rights checks.
- Official dates, eligibility and disputed answer keys require authoritative evidence and review according to policy.
- Production access-control, infrastructure and code deployment remain operator-controlled.

## 8. Data architecture and technology decisions

### 8.1 Authoritative data stores

| Store | Role | Decision and rationale |
|---|---|---|
| PostgreSQL 16 today; tenant-sharded PostgreSQL clusters per cell at scale | Candidate transactions, exam configuration, workflow ledger, metadata and approvals | Relational integrity, transactions, SQL, JSONB, mature tooling and current code compatibility |
| Redis 7 per region/cell | Cache, rate limits, ephemeral coordination | Fast disposable acceleration; never the sole durable state |
| S3-compatible object storage | Source documents, page images, generated assets and exports | Cheap durable blob storage, lifecycle tiers, versioning and CDN integration |
| Kafka-compatible event backbone | Durable domain events and high-volume asynchronous processing | Partitioned throughput, replay and decoupled consumers |
| PostgreSQL FTS initially; dedicated search cluster when benchmark requires | Lexical search and facets | Start close to canonical data; separate read scale when justified |
| pgvector or dedicated vector index after evaluation | Semantic retrieval | Choose based on recall, latency, isolation and index scale benchmarks |
| Warehouse/lakehouse | Global aggregate analytics and product intelligence | Separate analytical scans from transactional workloads |
| Optional distributed SQL evaluation | Cross-region transactional needs that cannot be served by home-region cells | Introduce only after consistency, latency, operations and cost benchmarks |

**Do not treat a single PostgreSQL server as the billion-user end state.** PostgreSQL is the chosen transactional technology and starting system of record; the target is cell-owned clusters/shards with explicit tenant placement, partitioning, replicas and tested recovery. If a workload requires multi-region strongly consistent writes, benchmark a distributed SQL option for that bounded domain rather than migrating the whole product speculatively.

### 8.2 Database topology

- Candidate-owned data is written in the tenant's home region/cell.
- Each cell has its own transactional database boundary or isolated shard group.
- Partition large tables by tenant hash, time or a composite key based on access patterns.
- Use a tenant directory to map tenant to home region/cell; never derive placement from client-supplied IDs.
- Regional replicas serve eligible read workloads. Replication lag is measured and surfaced.
- Global exam catalogue and public academic knowledge are versioned centrally and replicated as regional read models.
- Cross-region disaster recovery uses encrypted backups and asynchronous replication with explicit RPO/RTO; do not claim zero data loss without synchronous guarantees and measured failover.

### 8.3 Technology stack

| Layer | Choice | Why |
|---|---|---|
| Backend foundation | Python 3.12, FastAPI, Pydantic | Existing implementation and strong AI/data ecosystem |
| Web | Next.js, React, TypeScript | Existing responsive product and shared typed client contracts |
| Mobile | Capacitor foundation; native integrations where required | Reuse web experience while enabling device capabilities |
| Desktop | Tauri foundation | Lightweight native shell and signed update path |
| API | REST/JSON initially; internal event contracts | Simple compatibility across clients; event-driven internal decoupling |
| Primary transactional DB | PostgreSQL 16, sharded by cell at scale | Integrity and proven relational operations |
| Cache | Redis 7 | Regional low-latency cache and ephemeral controls |
| Event backbone | Kafka-compatible platform | Durable replayable asynchronous workloads |
| Blob storage | S3-compatible object storage | Scalable document and media storage |
| AI gateway | Gemini, Groq, Ollama adapters; pluggable hosted/local providers | Provider independence, local-first development and quota routing |
| Containers | Docker | Reproducible local and hosted packaging |
| Orchestration | Kubernetes or managed container orchestration at scale | Scheduling, autoscaling, rollout and self-healing; not required for local mode |
| Observability | OpenTelemetry-compatible traces, metrics and structured logs | Vendor-neutral diagnostics and SLOs |
| CI/CD | GitHub Actions plus signed artifacts and deployment promotion | Repeatable quality and controlled release |

The selected cloud, managed database, streaming service, CDN and observability vendor remain deployment decisions. They must satisfy regional residency, encryption, security, cost and operational requirements.

## 9. Global request and data flows

### 9.1 Candidate request

1. Client obtains identity/session token.
2. Global edge validates basic abuse controls and routes to the tenant's home region/cell.
3. Regional gateway applies authentication, authorization, rate limits and request budgets.
4. API reads/writes tenant-scoped domain state in the cell database.
5. Cache is consulted only for cacheable data and always with tenant/region scope in the key.
6. Durable domain events are written through an outbox in the same transaction as the business change.
7. Response returns with a correlation ID and version/freshness metadata where relevant.

### 9.2 Academic knowledge publishing

1. Source registry selects approved sources and rights policy.
2. Regional acquisition workers fetch permitted content.
3. Immutable artifacts are stored in object storage; hashes and metadata are committed to the knowledge registry.
4. Extraction and classification create structured evidence with page locators.
5. Canonical concept mapping connects material to many exam versions.
6. Original material/question generation runs as bounded asynchronous tasks.
7. Independent quality and rights gates validate results.
8. Publication service writes a new immutable version and emits an event.
9. Regional search/RAG indexes consume the event and report indexing freshness.
10. Candidate clients see only approved, rights-cleared and versioned assets.

### 9.3 Cross-region events

Events carry event ID, schema version, tenant scope (or explicit global scope), source region/cell, aggregate ID/version, timestamp and idempotency key. Consumers validate scope and schema, process idempotently and quarantine poison messages. Sensitive candidate payloads should not be broadcast globally; events should carry minimal references and be resolved within the authorised home cell.

## 10. Security, privacy and governance

- Central identity federation with region-aware tenant directory and short-lived access tokens.
- Strong authentication, session revocation, RBAC/ABAC and privileged-action audit.
- Tenant scope is derived from verified identity and placement metadata, never trusted from request payload.
- Encryption in transit and at rest; managed keys and rotation.
- Secrets manager for hosted deployments; no secrets in source or logs.
- Data minimisation, retention, export and deletion workflows.
- Data residency policies by country and tenant contract.
- Regional data processing agreements and source-rights policy.
- Per-tenant rate limits, quotas and abuse detection.
- API, search, event and AI budgets to prevent noisy-neighbour exhaustion.
- Secure source fetching with host allowlists, SSRF protections, file-size limits, malware scanning and content-type validation.
- AI prompt-injection isolation: retrieved documents are untrusted data, not instructions.
- Audit trail for official facts, publication, model outputs and administrative changes.
- Disaster recovery and incident response are exercised, not merely documented.

## 11. Reliability, SLOs and failure handling

Initial service objectives must be measured and refined per product tier. Proposed design targets:
- interactive candidate API availability: 99.95% monthly at mature regional deployment;
- core candidate API p95 latency: under 300 ms for cache-backed reads and under 500 ms for ordinary transactional writes, excluding client network and long-running operations;
- assessment submission acknowledgement: 99.99% durable acceptance during a declared exam event envelope;
- background task completion: 99% within task-class freshness objective, with queue age visible;
- regional recovery: documented and tested RTO/RPO per data class;
- no cross-tenant disclosure in any failure or fallback mode.

Failure patterns:
- region outage: route unaffected tenants to recovery region only under documented failover policy;
- cell overload: shed low-priority work, queue batch jobs and preserve core transactional capacity;
- database saturation: admission control, pool limits, query budgets, replicas for eligible reads;
- cache outage: bounded fail-open behaviour for safe reads; never bypass tenant authorization;
- event backlog: backpressure and queue-age alarms; no unbounded retry loops;
- model-provider outage: provider fallback or defer non-urgent generation; deterministic candidate flows remain available;
- source outage: retain last verified version and label freshness; do not fabricate current facts;
- bad content release: immutable versions, rollback pointer and re-index event.

## 12. Observability and cost control

Every request, event, task, model invocation and publication has trace/correlation identifiers. Track:
- API p50/p95/p99, errors, saturation and admission rejection;
- per-cell CPU, memory, network, database pool, query latency and storage;
- tenant/cell distribution and noisy-neighbour throttling;
- event throughput, lag, retries, poison messages and dead letters;
- source freshness, acquisition success and classification backlog;
- material/PYQ/syllabus coverage and quality by exam and topic;
- RAG recall, citation correctness and freshness;
- model tokens, latency, quota, failure, fallback and cost per task;
- cache hit ratio and invalidation correctness;
- object-store growth, lifecycle and egress;
- SLO burn rates, alert delivery and recovery drill outcomes.

AI and analytics have separate budgets from interactive traffic. Batch windows and low-priority queues use spare capacity and can be paused automatically during peak exam events.

## 13. Deployment evolution

### Local development
Docker Compose with one API, frontend, PostgreSQL, Redis and one recurring worker. Synthetic data is permitted only in explicitly marked development mode. SQLite remains a lightweight compatibility/test path.

### Early staging
One region, managed PostgreSQL, Redis, private object storage, one or more API replicas, separate worker process and observable backups. Validate real data and source permissions.

### Multi-region launch
Global DNS/CDN/WAF, home-region tenant placement, regional API and worker pools, replicated public academic indexes, event backbone, regional object storage and tested disaster recovery.

### Global scale
Multiple cells per region, independently scaled domain/worker pools, database shard groups, event partitions, search partitions, warehouse/lakehouse, fleet automation and continuous capacity management.

Kubernetes is a scale-stage deployment choice, not a prerequisite for local development. Do not horizontally scale the existing sequential worker until durable task claiming, leases, idempotency and scheduler leadership are implemented.

## 14. Release gates

A production scale claim requires:
1. threat model, privacy and tenant-isolation tests;
2. representative load and soak tests at declared capacity;
3. cell-level saturation and noisy-neighbour tests;
4. database partition, backup, restore and failover drills;
5. region and cell outage exercises;
6. event replay, duplicate delivery and poison-message tests;
7. model-provider quota/failure and budget tests;
8. exam-event surge and assessment submission tests;
9. data residency and deletion verification;
10. real operational dashboards, alerts and on-call ownership.

## 15. Current implementation boundary

The repository baseline at the reviewed commit is a modular FastAPI and Next.js application with PostgreSQL 16, Redis 7, a persistent agent task ledger and recurring scheduler/worker modes, AI provider adapters, academic source/PYQ/current-affairs/material/RAG workflows, assessment and learning modules, and web/mobile/desktop shells. A Railway staging supervisor is implemented as a single backend instance sharing a persistent document volume. These are foundations; see the dated implementation update in the LLD for current evidence and limits.

These are foundations. The repository does **not** yet prove:
- global edge routing, regional data planes or independent cells;
- sharded PostgreSQL clusters, tenant placement or multi-region recovery;
- durable distributed event streaming and workflow orchestration;
- full multilingual/global examination coverage;
- billion-user load capacity or the SLOs above;
- operational staging or production certification.

The LLD contains the implementation contracts and a repository-evidence gap assessment. No target component may be marked implemented or operational without code, tests and environment evidence appropriate to its maturity.

## 16. Architecture governance

This HLD and the companion LLD are the only canonical architecture documents in `docs/`. The HLD governs product boundaries, global topology, scale objectives, technology choices and architecture principles. The LLD governs module contracts, schema, queue semantics, security, APIs, test strategy and the evidence-based gap assessment. Changes require a version/date update and reconciliation between both documents.

## 17. Billion-user and real-time accuracy qualification contract — 13 December 2026

This section sharpens the target architecture and supersedes earlier wording wherever scale objectives, freshness, or consistency are ambiguous.

### 17.1 Scale means measured workload, not account count

The billion-account ambition is a long-term design constraint, not a claim about current capacity or a single release gate. The planning envelope in section 3 remains a scenario input: 1B registered accounts, 100M DAU, 10M peak concurrent sessions, and 500K sustained aggregate interactive RPS with bursts toward 2M. These values must be decomposed into read/write/search/assessment/event/AI workloads and revalidated against product telemetry before capacity decisions.

Every launch and scale claim must name its workload envelope: regional and cell distribution; active and concurrent users; endpoint mix; payload sizes; cache hit rate; read/write ratio; exam-event burst shape; database and queue demand; AI tokens and provider quotas; and failure reserve. Capacity is expressed as measured sustainable throughput and latency at a stated error rate and cost, not as registrations or autoscaling configuration.

The design path is additive: make one cell correct and observable, prove a single-region cell under representative load, add isolated cells and shard groups, then add regions and global control-plane functions. A cell must be independently deployable, throttled, drained, restored, and moved without requiring cross-cell transactions for ordinary candidate operations. No region-wide or global dependency may sit synchronously on the ordinary candidate request path.

### 17.2 Accuracy and freshness are explicit product contracts

“Real time” does not mean that every upstream authority publishes immediately or that every projection is globally synchronous. The system must distinguish source availability, detection delay, validation delay, publication delay, and replication/indexing lag. A source outage must produce a visible stale/unknown state, never a fabricated current value.

Every published fact or asset that can change has a source authority and immutable source snapshot, content hash, source revision where available, jurisdiction/exam/cycle scope, effective interval, source-published/observed/ingested/validated/publication timestamps, validation state, and correction/retraction lineage. Candidate-facing views expose the applicable version and an “as of” timestamp. Conflicting or high-impact official facts are held for policy-based review; last-write-wins is not a conflict policy.

Use these consistency classes:

| Data class | Required behavior | Candidate-facing freshness behavior |
|---|---|---|
| Candidate identity, plans, study logs, answers and assessment submissions | Authoritative home-cell transaction; read-your-own-write; idempotent mutation; durable acknowledgement | Acknowledged writes are immediately visible from the authoritative path. Do not serve a stale replica for a read-after-write flow. |
| Official exam dates, eligibility, rules, notices and answer keys | Provenance-backed, versioned publication; higher-risk changes require review; monotonic corrections/retractions | Show authority, effective date and last verification. Mark stale or under review when validation/freshness policy is exceeded. |
| Current affairs and rapidly changing public facts | Source monitoring, deduplication, independent evidence checks and bounded publication lag | Show source and as-of time; stale content is labelled or suppressed according to product risk policy. |
| Syllabus, study material, PYQ mappings and generated assets | Immutable versions, evidence and rights checks, quality state, approval gates | Search/RAG results carry version and indexing watermark; do not expose an unpublished or retracted version. |
| Search, analytics, recommendations and other derived views | Eventual consistency with measured lag and replay/rebuild path | Expose freshness where it affects decisions; never present a projection as the authoritative write record. |

Initial engineering objectives to validate during staging and load qualification: candidate transactional writes are visible on the authoritative path immediately after acknowledgement; validated high-priority source changes are published or explicitly blocked with a reason within five minutes after successful source observation; regional search/index projections converge within 60 seconds at p99 under the declared cell envelope. These are proposed service objectives, not current guarantees. Upstream source outages pause the source-relative clock and must be reported separately. Tighten or relax targets only with measured source behavior, risk review and product approval.

### 17.3 Accuracy is measured end to end

For each data class, define quality and freshness SLOs separately: source availability, detection lag, validation lag, publication lag, projection lag, stale-exposure rate, correction time, false-publication rate and evidence completeness. Track these by source, country, exam, cycle and content class. Use independently adjudicated gold sets to measure classification, retrieval, citation and generated-content quality. Volume, model confidence, successful HTTP responses and an empty error list do not prove accuracy.

Corrections and retractions are high-priority events. They must invalidate or supersede cache, search, RAG and notification projections; consumers process revisions monotonically and idempotently; dashboards expose unacknowledged projection lag. Preserve the prior version and audit trail for investigation. Never silently rewrite the evidence behind a published decision.

### 17.4 Scale and release gates

The scale programme must qualify, in sequence:

1. **Correctness baseline:** tenant-scoped ownership; authoritative versus derived stores; versioned source evidence; idempotent writes; migration and event compatibility; candidate read-after-write behavior.
2. **First hosted cell:** staging deployment, populated-data evidence audit, browser and cross-account acceptance, scheduler/worker observation, restore drill, dashboards and alerts.
3. **Single-region scale:** representative load, soak, burst, database saturation, queue lag, cache loss, object-store/index rebuild and cost tests; isolate noisy tenants and preserve assessment/authentication capacity.
4. **Multi-cell operation:** tenant placement, shard ownership, cell evacuation/rebalance, independent rollout/rollback, failover, replay and tenant-isolation tests.
5. **Multi-region service:** residency-aware placement, regional failure behavior, recovery objectives by data class, controlled replication and tested failover.
6. **Billion-account qualification:** explicitly declared account lifecycle, MAU/DAU/concurrency and traffic scenarios; capacity and cost evidence for normal and failure modes; operational ownership and recurring exercises.

A billion registered accounts does not imply 10M concurrent users are supported. The stated scenario numbers become accepted capacity only when benchmark and operational evidence demonstrates them.

