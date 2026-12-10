> **Architecture authority notice (10 December 2026):** This document is retained as historical or subsystem-level reference. The canonical product architecture is now [High-Level Design](HIGH_LEVEL_DESIGN.md), [Low-Level Design](LOW_LEVEL_DESIGN.md), and [Implementation Gap Analysis](IMPLEMENTATION_GAP_ANALYSIS.md). Where a target description here conflicts with the HLD/LLD, use the canonical documents. Historical implementation details remain useful only when consistent with the current repository snapshot.

# PrepCompass — Scalability and Performance Architecture

**Status:** Target architecture and delivery contract  
**Applies to:** Local-first development, release-candidate, and future hosted deployments  
**Decision principle:** Scale by measured workload. PostgreSQL remains authoritative; add distributed infrastructure only where it removes a demonstrated bottleneck.

## 1. Executive decision

PrepCompass should evolve as a modular, stateless application with a durable PostgreSQL core, a shared cache, independently scalable background workers, and object storage for source documents and generated artifacts.

The product must support multiple exams and attempt years, candidate accounts, source acquisition, automatic classification, RAG study material, practice generation, and long-running AI tasks without making page requests wait for ingestion or model inference.

This is deliberately not a microservice-per-feature design. Begin with a modular FastAPI application and separately deployable worker processes. Split a module into a service only when measured throughput, isolation, deployment cadence, or ownership justifies the operational cost.

## 2. Logical architecture

```mermaid
flowchart TB
  U[Web / PWA / Mobile clients] --> EDGE[HTTPS edge: CDN, WAF, rate limits]
  EDGE --> FE[Stateless Next.js frontend]
  FE --> API[FastAPI application replicas]
  API --> AUTH[Authentication and tenant authorization]
  API --> PG[(PostgreSQL primary)]
  API --> RC[(Redis shared cache)]
  API --> OUTBOX[Transactional outbox]
  OUTBOX --> Q[Durable job queue]
  Q --> W[Independent worker pool]
  W --> PG
  W --> OBJ[(S3-compatible object storage)]
  W --> AI[Free / local / approved AI providers]
  API --> SEARCH[Postgres FTS + pgvector]
  W --> SEARCH
  PG --> REPLICA[(Read replicas - later)]
  API --> OBS[Metrics, logs, traces]
  W --> OBS
```

The diagram is the target state, not a claim that every component is already deployed. Current implementation and gaps are listed in section 11.

## 3. Application and API tier

- Keep the HTTP API stateless. Persist sessions, plans, progress, job state, and preferences in shared stores; do not rely on process memory for cross-request state.
- Run multiple API replicas behind a load balancer when needed. Frontend assets should be CDN-cached; authenticated API responses must not be publicly cached.
- Keep request handlers short. Source crawling, PDF extraction/OCR, embedding, classification, magazine drafting, and mock generation run as jobs.
- Use bounded request timeouts, payload limits, per-user and per-IP rate limits, and concurrency limits for expensive AI endpoints.
- Paginate every unbounded list. Use cursor/keyset pagination for large time-ordered collections; avoid returning entire PYQ, current-affairs, or knowledge corpora.
- Validate and authorize at the API boundary. Every candidate-owned query must include the authenticated owner scope; never accept a client-supplied owner ID as authority.
- Use idempotency keys for retryable write endpoints and job submission.

## 4. Data architecture

### PostgreSQL — system of record

PostgreSQL remains authoritative for accounts, exam catalogues, syllabus taxonomy, source provenance, PYQ metadata and approved questions, current affairs, study plans, progress, assessments, job state, and audit records.

- Keep transactional writes normalized. Use explicit foreign keys, uniqueness constraints, check constraints, and migrations.
- Add composite indexes from observed query plans, especially tenant + status/date, exam + topic + year, and source + acquisition status.
- Use EXPLAIN (ANALYZE, BUFFERS) on representative slow queries before adding indexes.
- Keep user-owned data scoped by owner ID. Evaluate PostgreSQL row-level security as defence in depth after application predicates and migration paths are fully tested.
- Use short transactions; never hold a database transaction open while waiting for network fetches or AI inference.
- Store UTC timestamps and stable canonical identifiers. Keep source hashes, fetch timestamps, rights status, extraction status, and classifier provenance.

### Object storage — documents and artifacts

Move large PDFs, page images, OCR outputs, exports, and generated magazines to S3-compatible object storage when hosted deployments or document volume justify it. PostgreSQL stores metadata, object keys, hashes, rights, ownership, and lifecycle state—not large binary payloads. Use private buckets, short-lived signed URLs, encryption, retention policies, and malware/content validation.

Local-first installations may use a filesystem-backed adapter with the same logical interface. Do not make object storage mandatory for the local developer experience.

### Search and RAG

- Start with PostgreSQL full-text search and pgvector so transactional provenance and retrieval filters stay close.
- Enforce exam, stage, topic, rights, and owner filters before returning evidence.
- Keep source text, chunks, embeddings, citations, and source metadata versioned and traceable.
- Rebuild embeddings asynchronously and incrementally; use content hashes to skip unchanged documents.
- Consider a dedicated search engine only when measured search load, corpus size, or ranking requirements exceed PostgreSQL's practical envelope. Do not introduce OpenSearch/Elasticsearch by default.
- Retrieval evaluation (precision@k, recall@k, MRR, citation validity, tenant leakage) is a release gate, not an optional dashboard.

## 5. Cache strategy

Redis is a disposable shared cache and coordination primitive, never the source of truth.

- Cache only shared, versioned catalogues and expensive derived reads with explicit TTLs.
- Namespace keys by schema/version and relevant exam, topic, locale, and content version.
- Invalidate on writes using explicit namespace/version changes or targeted invalidation. TTL is a safety net, not the only consistency mechanism.
- Never cache passwords, session secrets, private candidate records, answer keys before submission, or authorization decisions.
- Use bounded memory, eviction policy, connection timeouts, circuit-breaking/fail-open behaviour, and health metrics.
- Treat cache misses and Redis outages as normal; the PostgreSQL-backed path must remain correct.

## 6. Background jobs and ingestion

All long-running work is asynchronous and independently scalable.

1. API transaction writes the domain change and an outbox event atomically.
2. A dispatcher publishes the event to the durable queue.
3. Workers claim jobs with leases and heartbeat/visibility extension.
4. Every job has a stable idempotency key, bounded retries with exponential backoff and jitter, and a terminal dead-letter state.
5. Persist attempt count, next retry, source/version, job owner/scope, and structured error classification.
6. Use per-source concurrency/rate limits, robots/terms/rights policies, conditional requests, content hashes, and deduplication.
7. Workers acknowledge only after durable results are committed. A crash must not lose work or duplicate user-visible records.
8. Admin review is reserved for rights, low-confidence, malformed, or conflicting evidence—not routine candidate-side topic tagging.

Do not use an in-process background task as the durable queue. Redis Streams or a managed queue may be used initially, with PostgreSQL outbox as the reliability boundary. Choose the queue implementation based on operational evidence.

## 7. Database connection and capacity management

Connection pools must be bounded and budgeted across every process.

```text
maximum possible DB connections
  = API replicas × API workers × API pool max
  + job workers × worker pool max
  + migration / admin / monitoring reserve
```

This total must remain below the database connection budget with operational headroom. Set pool acquisition timeouts, maximum lifetime, idle handling, and health checks. Use PgBouncer when replica/worker growth makes direct connections inefficient. Do not simply increase pool sizes to hide slow queries.

Use a separate migration job and one controlled migration owner per deployment. Backups must be encrypted, retained, and restore-tested; point-in-time recovery/WAL archiving is required for hosted production.

## 8. Scaling model

| Tier | Application | Data | Operational gate |
|---|---|---|---|
| Local / single user | One API + one worker | Local PostgreSQL/SQLite adapter; optional local Redis | Developer smoke tests |
| Small hosted beta | 2+ stateless API replicas; 1–N workers | Managed PostgreSQL primary; shared Redis; object storage | Isolation, restore, baseline load test |
| Growing usage | Autoscaled API; queues partitioned by job class; worker concurrency per provider | PgBouncer; read replica for safe read workloads; FTS/pgvector tuning | p95 latency, queue lag, DB saturation |
| Large corpus / high throughput | Independently scaled ingestion, OCR, embedding and generation workers | Partition selected high-volume time-series tables; dedicated search only if proven necessary | Capacity forecast, failover and recovery drills |

Partition only tables whose measured size/write pattern benefits (for example, immutable ingestion events or audit history). Avoid premature partitioning of small catalogues and transactional tables.

## 9. Performance and reliability objectives

These are proposed engineering targets, not measured current performance. Establish a baseline before enforcing them.

| Indicator | Initial target |
|---|---:|
| API read latency, p95 (excluding AI generation) | ≤ 300 ms |
| API write latency, p95 (excluding external calls) | ≤ 500 ms |
| API availability in hosted beta | ≥ 99.5% monthly |
| Background queue age for normal ingestion | < 5 minutes |
| Interactive page data response | ≤ 1 second p95 on representative broadband |
| Cache outage | No correctness failure; graceful uncached operation |
| Restore objective | Proposed RPO ≤ 15 minutes / RTO ≤ 4 hours, subject to tested infrastructure |

Instrument route latency, DB query duration, pool wait time, active connections, cache hit/miss/error rate, queue depth/age, retry/dead-letter counts, ingestion freshness, provider latency/error rate, and retrieval quality. Use structured logs with correlation IDs; never log credentials, raw private documents, or sensitive user data.

## 10. Security, privacy, and tenant isolation

- HTTPS everywhere outside local development; secure cookies, CSRF/origin controls where applicable, and strict CORS.
- Secrets in environment-specific secret stores; rotate credentials and never share dev/release credentials.
- Separate dev, test, release-candidate, and production databases, object roots, Redis namespaces, queue names, AI credentials, and backups.
- Synthetic fixtures must be explicitly labelled and blocked from release ingestion and user-visible production data.
- Enforce tenant filters in every repository/query path and test cross-account reads, writes, exports, search, cache keys, and job payloads.
- Encrypt backups and object storage; define retention and deletion workflows for accounts and private uploads.
- Keep rights metadata separate from extraction status. A public URL does not automatically grant permission to store or redistribute its content.

## 11. Current implementation versus target

### Implemented foundations (verify against the deployed revision)

- FastAPI modular monolith and Next.js frontend.
- PostgreSQL as the Docker default, with SQLite compatibility used by tests/development.
- Redis shared cache and bounded PostgreSQL connection-pool foundation is merged in PR #82. This is not production-certified until representative load, saturation, cache-failure and recovery testing passes.
- Source acquisition, content provenance, classification, RAG, and background-worker foundations.
- Separate dev/release Compose setup and population runbook in PR #77; the user's local databases are created only after the documented commands are run.
- Browser route acceptance and evidence-grounded practice generation in the merged work.

### Not yet certified / future work

- Multi-replica hosted deployment, load balancer/CDN/WAF configuration, autoscaling, and deployment rollback.
- Durable outbox + distributed queue leases, dead-letter operations, and crash/retry drills.
- S3-compatible object storage adapter and migration of existing binary data.
- PgBouncer/read replicas, tested failover, PITR and restore-time objectives.
- Load and soak tests using realistic concurrent users, document sizes, and AI-provider quotas.
- Production-grade dashboards, tracing, alerting, on-call runbooks, and cost budgets.
- Full accessibility, security penetration, and disaster-recovery certification.

## 12. Required delivery sequence

1. Correctness first: merge only green, conflict-free PRs; fix failing tests and stale branches.
2. Data boundaries: verify separate dev/release environments, tenant isolation, rights/provenance, and reproducible migrations.
3. Performance baseline: seed representative data; capture query plans, API p50/p95/p99, DB pool wait, cache hit rate, and queue lag.
4. Bounded concurrency: tune API/worker pools from the database connection budget; add rate limits and backpressure.
5. Reliable jobs: implement transactional outbox, idempotent workers, leases, retries, and dead-letter recovery.
6. Hosted foundations: object storage, secret management, TLS, backups/PITR, health/readiness probes, and deployment rollback.
7. Scale-out proof: run load/soak tests, cache failure tests, worker crash tests, DB saturation tests, and restore/failover drills.
8. Search evolution: tune Postgres FTS/pgvector; add dedicated search only after measured need.

Each step must have automated tests, an operator runbook, measurable exit criteria, and an explicit statement of what remains unverified. A successful build or unit suite alone does not certify production scalability.
