> **Architecture authority notice (10 December 2026):** This document is retained as historical or subsystem-level reference. The canonical product architecture is now [High-Level Design](HIGH_LEVEL_DESIGN.md), [Low-Level Design](LOW_LEVEL_DESIGN.md), and [Implementation Gap Analysis](IMPLEMENTATION_GAP_ANALYSIS.md). Where a target description here conflicts with the HLD/LLD, use the canonical documents. Historical implementation details remain useful only when consistent with the current repository snapshot.

# PrepCompass data and performance architecture

## Decision: PostgreSQL is the system of record, not the only datastore

PrepCompass has strongly relational data: users, sessions, exam attempts, syllabus hierarchies,
PYQs, topic crosswalks, source provenance, review states, study logs and assessment responses.
These require transactions, foreign keys, uniqueness, joins and consistent updates. PostgreSQL
is therefore the authoritative system of record.

We do not need to add MongoDB, Cassandra or a graph database merely because they are available.
That would create multiple sources of truth, synchronization jobs, operational cost and failure
modes before the product has demonstrated a workload that needs them.

Use purpose-built supporting stores where their strengths are clear:

| Technology | Role | Status |
|---|---|---|
| PostgreSQL | Transactional system of record; relational data and JSONB metadata | Current primary DB |
| Redis | Shared short-lived cache, rate limits, distributed coordination and queue primitives | Cache service and cache-aside layer added |
| Object storage (S3-compatible) | Original PDFs, uploads, generated files and immutable artifacts | Future production storage adapter; current local file storage |
| PostgreSQL full-text / pgvector | Search and embeddings where suitable | Evaluate and benchmark; current RAG reports lexical retrieval |
| Dedicated search engine (OpenSearch/Elasticsearch) | Large-scale faceted and full-text search if PostgreSQL search becomes a bottleneck | Not currently deployed |
| MongoDB / Cassandra / Neo4j | Only if a proven document, wide-column or graph workload justifies them | Not selected |

## Current performance work

- PostgreSQL connections now use a bounded psycopg connection pool per process.
- Pool sizing is configurable through `DB_POOL_MIN_SIZE`, `DB_POOL_MAX_SIZE`,
  `DB_POOL_TIMEOUT` and `DB_POOL_MAX_LIFETIME`.
- Redis 7 is added to local Compose with bounded memory and an LRU eviction policy.
- A shared cache-aside helper supports JSON values, namespaced keys, TTLs and namespace
  invalidation. Redis failure is fail-open: requests continue against PostgreSQL.
- Shared, non-user-specific catalogue and coverage reads use short TTLs. Candidate-private
  records and authentication/session responses are deliberately not cached.
- Health output exposes Redis and PostgreSQL pool status.

Cache TTLs are correctness/performance trade-offs: catalogue data is cached for 1–5 minutes,
and coverage data for 1 minute. Changes may take up to the TTL to appear unless an explicit
namespace invalidation is issued. Do not cache private responses without a user-scoped key.

## Vertical scaling path

1. Increase CPU and RAM for API and worker containers independently.
2. Tune PostgreSQL memory, shared buffers, work memory, WAL/checkpoint settings, storage IOPS
   and connection limits against measured workload.
3. Tune pool sizes with the formula:
   `API replicas × API processes per replica × pool max`
   plus worker and administrative connections. Keep this below PostgreSQL's usable connection
   budget; use PgBouncer when connection fan-out warrants it.
4. Add indexes based on `EXPLAIN (ANALYZE, BUFFERS)`, slow-query logs and real query patterns.
5. Move large PDFs and derived artifacts out of the database and local container filesystem
   into durable object storage.

## Horizontal scaling path

- API: stateless replicas behind a load balancer; keep sessions and cache shared, and uploads
  in object storage. The current Compose file is a single-node development stack, not a
  production load balancer.
- Workers: separate ingestion, OCR, classification, magazine generation and notification
  queues. Before running multiple copies of a scheduler, add durable job leases/locks,
  idempotency keys, retries, dead-letter handling and per-provider concurrency limits.
- PostgreSQL: begin with one primary. Add read replicas only for measured read pressure and
  route only safe, read-only queries to them. Keep writes and read-after-write flows on primary.
  Use partitioning for very large time-series/audit tables only after volume and query evidence.
- Redis: shared cache across API replicas. Redis is not the source of truth; cache loss must
  never lose candidate records or ingestion state.
- Search: use PostgreSQL FTS/pgvector while it meets latency and relevance goals; move to a
  dedicated search cluster only when benchmark results justify the additional system.

## Required production engineering before claiming horizontal readiness

- External load balancer / ingress, TLS termination and health/readiness probes.
- Distributed job queue with durable leases and idempotent consumers.
- Shared object storage, malware scanning and retention policies for uploaded documents.
- PostgreSQL backup/PITR, restore drills, connection budget and replica failover tests.
- Redis authentication, private networking, persistence policy appropriate to cache/queue role,
  memory alerts and failover.
- Metrics/traces/logs: request latency percentiles, DB pool wait time, slow queries, cache hit
  ratio, queue age/depth, worker throughput, error rates and saturation.
- Load tests with realistic multi-user exam, PYQ search, current-affairs and RAG workloads.

## Important limitation

Adding Redis and a connection pool is a useful performance foundation, not proof of scale.
We must benchmark representative workloads, validate cache invalidation, test concurrency and
failover, and establish capacity limits before setting user or throughput claims.
