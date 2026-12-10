# PrepCompass — High-Level Design (HLD)

**Document status:** Canonical product and architecture baseline  
**Version:** 1.0  
**Date:** 10 December 2026  
**Applies to:** Local-first development, staging and future hosted releases  
**Authority:** This document defines the target architecture. Implementation status is recorded separately in the Implementation Gap Analysis and must not be inferred from a target diagram.

## 1. Executive vision

PrepCompass is an autonomous, evidence-grounded civil-services preparation ecosystem. It combines a multi-exam candidate application, a versioned academic knowledge platform, a controlled network of specialist AI agents, and an operational control plane.

A candidate selects examinations and attempt years, sets realistic study availability, studies, practises and records progress. PrepCompass takes responsibility for discovering and maintaining examination intelligence, syllabus versions, permitted source material, PYQ metadata, current-affairs relevance, original learning content, practice assessments, revision recommendations and notifications.

The product is not a chatbot, a static content catalogue, or a collection of unrelated exam pages. It is an academic operating system whose content and workflows improve through measurable, governed cycles.

### 1.1 Product principles

1. **Candidate effort is for learning, not data administration.** Candidates must not manually classify PYQs, syllabus topics, current affairs or resources. Internal review is reserved for uncertain, conflicting, rights-sensitive or high-impact evidence.
2. **Evidence before publication.** Every important academic assertion, official date, syllabus change, answer key and generated learning asset must retain source provenance and a validation state.
3. **One shared knowledge base, many exam views.** Common knowledge is reused across UPSC CSE, IFoS, UPPCS, ACF/RFO and future examinations, while relevance, depth, paper mapping and practice remain exam-specific.
4. **Controlled autonomy.** Agents execute bounded, versioned tasks under an orchestrator. They do not have unrestricted authority to publish arbitrary claims, alter production infrastructure or deploy their own code.
5. **Quality is measured, not inferred from volume.** Module count, generated question count and successful worker starts are not quality metrics by themselves.
6. **Reliable background work.** Long-running acquisition, extraction, classification, generation and indexing must be resumable, idempotent and observable.
7. **Local-first, cloud-capable.** The same domain contracts should work in a local developer installation and a hosted environment without requiring paid model inference.
8. **Modular monolith before microservices.** Keep domain boundaries explicit inside FastAPI and split deployment units only when workload, reliability or team ownership justifies it.
9. **Privacy and rights by design.** Candidate data is tenant-scoped. Source permissions are tracked independently from whether a document can technically be fetched.
10. **Five-year planning horizon.** Exam targets and preparation plans can span up to five years, subject to official eligibility and exam-cycle data.

## 2. Scope and examination coverage

Initial supported examination families:
- UPSC Civil Services Examination (CSE)
- Indian Forest Service (IFoS)
- UPPSC Combined State/Upper Subordinate Services (UPPCS)
- UPPSC Assistant Conservator of Forest / Range Forest Officer (ACF/RFO)

The domain model must support additional examinations without duplicating the academic platform. An examination is a versioned configuration of stages, papers, syllabus nodes, eligibility rules, calendar events, source references and assessment blueprints.

The system supports:
- multiple active exam targets per candidate;
- attempt years up to five years ahead;
- preliminary, mains, interview and specialist stages where applicable;
- shared topic identity with examination-specific crosswalks;
- examination-specific daily plans, current-affairs relevance, tests and analytics;
- a source-backed calendar with review gates for uncertain notices.

## 3. System context and architecture

### 3.1 Context diagram

~~~mermaid
flowchart TB
  C[Candidate] --> CLIENT[PrepCompass Web / Mobile / Desktop]
  A[Academic Operator] --> ADMIN[Academic Intelligence Control Centre]
  CLIENT --> API[FastAPI Application API]
  ADMIN --> API
  API --> AUTH[Identity and Tenant Authorization]
  API --> DOMAIN[Academic and Candidate Domain Modules]
  DOMAIN --> PG[(PostgreSQL System of Record)]
  DOMAIN --> REDIS[(Redis Cache)]
  DOMAIN --> RAG[Knowledge Retrieval]
  ORCH[Academic Intelligence Orchestrator] --> JOBS[Durable Job and Workflow Service]
  JOBS --> AGENTS[Specialist Agent Workers]
  AGENTS --> SOURCES[Official and Licensed Sources]
  AGENTS --> AI[Gemini / Groq / Ollama Model Gateway]
  AGENTS --> PG
  AGENTS --> OBJECTS[Document and Artifact Storage]
  AGENTS --> QA[Quality, Rights and Publication Gates]
  QA --> PG
  RAG --> PG
  RAG --> EMBED[Optional Local Embedding Runtime]
  API --> OBS[Logs, Metrics, Traces and Alerts]
  JOBS --> OBS
  AGENTS --> OBS
~~~

The diagram shows the target system. The current repository has several domain modules and one recurring worker, but not every target box is implemented. See the gap analysis.

### 3.2 Logical layers

| Layer | Responsibility | Main components |
|---|---|---|
| Experience | Deliver a coherent candidate and operator experience | Next.js web app, mobile wrapper, desktop shell |
| API and identity | Authenticate, authorize, validate and expose stable contracts | FastAPI, session management, request validation |
| Domain services | Own academic and candidate business rules | Exam, syllabus, source, PYQ, current affairs, planner, assessment, learning, notification modules |
| Agent control plane | Schedule, route, execute, resume and audit autonomous work | Orchestrator, registry, policies, durable jobs, run ledger |
| Specialist agents | Perform bounded academic and operational work | Exam, syllabus, content, CA, PYQ, assessment, candidate, RAG, quality and platform agents |
| Knowledge platform | Store canonical, versioned, evidence-linked academic data | PostgreSQL, source archive, taxonomy, content, questions, retrieval indexes |
| Infrastructure | Provide cache, model inference, storage and observability | Redis, AI provider adapters, filesystem/S3 adapter, monitoring |

## 4. End-to-end operating flows

### 4.1 Candidate onboarding and preparation

~~~mermaid
flowchart TD
  SIGNUP[Register and Sign In] --> PROFILE[Create Candidate Profile]
  PROFILE --> TARGETS[Select Exams and Attempt Years]
  TARGETS --> AVAIL[Set Days, Hours and Rest Day]
  AVAIL --> DIAG[Baseline Diagnostic and Existing Progress]
  DIAG --> PLAN[Generate Integrated Preparation Roadmap]
  PLAN --> DAILY[Create Daily and Weekly Tasks]
  DAILY --> LEARN[Study Versioned Material]
  LEARN --> PRACTISE[Attempt PYQs and Tests]
  PRACTISE --> LOG[Record Study and Assessment Events]
  LOG --> ANALYSE[Update Mastery and Performance]
  ANALYSE --> ADAPT[Revise Priorities and Revision Schedule]
  ADAPT --> DAILY
~~~

The planner is deterministic for constraints such as available hours, study days, rest days, dates and dependencies. AI may recommend priorities and explain trade-offs, but must not silently violate candidate availability or official exam constraints.

### 4.2 Academic content production

~~~mermaid
flowchart TD
  TRIGGER[Schedule, New Evidence or Coverage Gap] --> DISCOVER[Discover Approved Source]
  DISCOVER --> FETCH[Fetch and Archive Permitted Content]
  FETCH --> EXTRACT[Extract Text, Tables and Pages]
  EXTRACT --> NORMALISE[Clean, Hash and Deduplicate]
  NORMALISE --> CLASSIFY[Classify Exam, Stage, Subject and Topic]
  CLASSIFY --> PROVENANCE[Attach Source, Rights and Confidence]
  PROVENANCE --> GAP[Measure Curriculum Coverage]
  GAP --> DRAFT[Create or Enhance Original Learning Asset]
  DRAFT --> QA[Academic, Citation, Rights and Duplicate Checks]
  QA --> DECISION{Publication Gate}
  DECISION -->|Pass| VERSION[Publish New Version]
  DECISION -->|Review| HUMAN[Operator Review Queue]
  DECISION -->|Fail| REPAIR[Repair or Reject]
  HUMAN -->|Approve| VERSION
  HUMAN -->|Reject| REPAIR
  VERSION --> INDEX[Refresh Search and RAG]
  VERSION --> ASSESS[Refresh Related Questions and Tests]
~~~

Source discovery, acquisition, extraction, classification, generation and publication are separate states. A discovered link is not an acquired document; an acquired PDF is not a verified PYQ; a generated draft is not approved learning material.

### 4.3 Official exam and syllabus change

1. Poll only allowlisted official source hosts using safe request limits and conditional requests.
2. Store a source snapshot, fetch timestamp, content hash and source identity.
3. Detect whether the source changed; preserve previous versions.
4. Extract notice text and candidate facts such as exam date, application deadline, eligibility or syllabus changes.
5. Validate extracted dates against explicit evidence excerpts and source identity.
6. Create a proposal with confidence and impact. Conflicting or high-impact facts remain pending review.
7. On approval, update the canonical exam calendar or syllabus version.
8. Identify affected candidate targets, study plans, content modules, tests and notifications.
9. Re-index affected knowledge and publish a traceable change event.

Official dates must never be invented from historical patterns. A missing date is represented as unknown, not predicted.

### 4.4 PYQ pipeline

1. Discover a paper from an official examination source.
2. Record the paper URL, publisher, year, stage, paper identity and rights status.
3. Acquire only permitted files; preserve original bytes and hashes where allowed.
4. Extract page-aware questions and retain page references.
5. Verify paper identity and extraction completeness.
6. Map each question to exam, cycle, stage, paper, canonical subject and topic.
7. Link an official answer key only when a verifiable source exists; preserve answer-key versions and corrections.
8. Auto-publish high-confidence deterministic mappings where policy permits; route uncertain classifications and ambiguous answers to internal review.
9. Use approved questions for trend analysis, coverage metrics and candidate practice.

Candidate users never become the classification workforce. Human review is an internal exception process.

### 4.5 Test-paper factory

The test factory consumes a versioned syllabus, approved knowledge, verified PYQ patterns, blueprint constraints and a target difficulty distribution. It creates original practice questions, answer explanations and a paper. Independent validators check source support, correctness, ambiguity, duplicate similarity, topic mapping, difficulty and paper-pattern compliance. A failed question is repaired or excluded. Only a validated paper is released. Generated practice is always labelled as PrepCompass practice, never as an official PYQ.

### 4.6 Continuous learning loop

Submitted and scored assessment responses update evidence-weighted topic mastery. The learning engine calculates weak areas and due revisions, then proposes targeted practice and plan adjustments. Mastery is not inferred from unsubmitted attempts, unverified answer keys or mere content views. The UI must explain what evidence contributed to a score.

## 5. Agentic intelligence architecture

### 5.1 Orchestrator and specialist roles

The Academic Intelligence Orchestrator owns coordination, not subject-matter truth. It:
- accepts scheduled, event-driven and operator-triggered work;
- resolves agent capability and version from the registry;
- checks policy, scope, permissions, budgets and dependencies;
- creates durable workflow and task records;
- dispatches work to bounded workers;
- tracks leases, heartbeats, retries, deadlines and cancellation;
- validates output contracts and routes results to independent quality gates;
- records decisions, provider/model/prompt versions and side effects;
- resumes interrupted workflows and exposes operational state.

The 118-role inventory is a logical capability catalogue, not 118 always-running LLM processes. Implement related capabilities as bounded tasks and specialist workflows. Multiple roles may share one implementation when tools, policy and validation are the same.

### 5.2 Specialist groups

| Group | Responsibilities |
|---|---|
| Coordination and memory | Orchestrator, planning, prioritisation, dependency management, workflow history and agent memory |
| Exam intelligence | Exam discovery, official notices, calendar, eligibility, pattern and notification monitoring |
| Syllabus intelligence | Acquisition, versioning, classification, change detection, topic crosswalk and coverage |
| Study-material intelligence | Discovery, extraction, original content, enhancement, revision notes and gap detection |
| Subject specialists | History, polity, economy, geography, environment, science, agriculture, IR, security, ethics, society, CSAT, UP studies, forestry and geology |
| Current-affairs intelligence | Discovery, verification, deduplication, classification, multi-exam mapping, digests and magazines |
| PYQ intelligence | Discovery, acquisition, extraction, paper verification, classification, answer-key mapping and trend analysis |
| Assessment intelligence | Blueprinting, question generation, validation, test assembly, scoring, answer feedback and model answers |
| Candidate intelligence | Diagnostics, planning, daily allocation, adaptive learning, spaced revision, weakness and readiness analysis |
| Knowledge and RAG | Ingestion, chunking, indexing, retrieval, context assembly, citations, freshness and conflict resolution |
| Quality and governance | Academic validation, rights, citation, coverage, consistency, publication, rollback and agent evaluation |
| Platform operations | Source health, data integrity, worker health, security, performance, backups, release and cross-platform checks |

### 5.3 Autonomy and approval policy

| Operation | Default mode |
|---|---|
| Fetch an allowlisted public source and record metadata | Automatic within rate and rights policy |
| Deduplicate content and refresh deterministic metadata | Automatic |
| Suggest exam/topic mappings | Automatic proposal; publish only above validated confidence threshold |
| Generate original notes and practice questions | Automatic draft; independent quality gate before publication |
| Change official exam dates or eligibility | Review required unless source and deterministic validation policy explicitly authorise it |
| Interpret a syllabus change with ambiguous meaning | Review required |
| Resolve disputed answer keys or factual conflicts | Review required |
| Change access-control rules, production infrastructure or deploy code | Recommendation and explicit operator approval |
| Alter candidate plan | Generate proposal; preserve candidate constraints and user control |

### 5.4 Agent registry and contract

Every executable agent definition must declare:
- stable agent ID and semantic version;
- purpose, domain owner and supported task types;
- trigger policy and schedule;
- input and output JSON schema versions;
- required tools, source allowlist and data scope;
- dependencies and expected side effects;
- model/provider policy and token/time/resource budgets;
- retryability and idempotency strategy;
- quality checks and confidence thresholds;
- publication autonomy mode;
- success metrics and alert thresholds.

Agent output is structured data, not free-form text alone. A result must identify evidence references and validation outcomes.

## 6. Academic knowledge platform

### 6.1 Canonical data concepts

- **Exam and exam cycle:** stable examination identity and annual attempt configuration.
- **Stage and paper:** prelims, mains, interview and specialist papers.
- **Syllabus version and node:** official version, hierarchy and effective cycle.
- **Topic identity and crosswalk:** canonical reusable topic with exam-specific mappings.
- **Source and source snapshot:** publisher, authority, host allowlist, fetch state, hash, timestamps and rights.
- **Document and page:** original/derived artifact identity and page-level extraction provenance.
- **PYQ paper and question:** verified paper identity, extracted question, mappings and answer-key versions.
- **Current-affairs item and exam/topic tags:** one verified event with multiple independent exam mappings.
- **Learning asset and version:** original notes, revision material, diagrams and references.
- **Question bank and test:** original practice items, blueprints, validations and versioned papers.
- **Candidate target, plan and learning event:** tenant-scoped preparation and performance evidence.
- **Agent definition, workflow, job, run and audit event:** durable autonomous execution history.

### 6.2 Database decision

**PostgreSQL 16 is the authoritative system of record.**

Why:
- The domain is strongly relational: candidates, targets, exams, syllabus hierarchy, PYQs, mappings, evidence, approvals, tests and study history need foreign keys, constraints, joins and transactions.
- Multiple API and worker processes need a shared transactional store and safe concurrency.
- JSONB supports flexible metadata while core identity and relationships remain normalized.
- PostgreSQL provides mature indexing, full-text search, backup/restore and operational tooling.
- It avoids the consistency and operational overhead of introducing several databases before a measured need exists.

**SQLite remains a compatibility adapter**, useful for lightweight tests, legacy paths and local single-process scenarios. It is not the preferred multi-worker release authority. PostgreSQL parity must be tested for every module and migration.

**Redis 7 is a disposable shared cache**, not the source of truth and not, by itself, the durable job queue. Cache loss must not lose candidate data or workflow state.

**Search and RAG:** use PostgreSQL full-text search where it meets relevance and latency needs. Optional local Ollama embeddings are supported by a separate semantic layer. The current semantic implementation stores embedding vectors as JSON and computes similarity in application code; pgvector is a future option, not a currently proven dependency. Evaluate retrieval quality before adopting a dedicated search cluster.

**Object storage:** use a storage abstraction. Local filesystem is suitable for local-first development; private S3-compatible object storage is the hosted target for source files, page images, exports and generated artifacts. PostgreSQL stores metadata, hashes, ownership, rights and object keys rather than large binaries.

No MongoDB, Cassandra, Neo4j or OpenSearch is selected initially. Add a new datastore only after a documented workload and benchmark justify it.

## 7. Technology stack and rationale

| Component | Selected technology | Why |
|---|---|---|
| Backend | Python 3.12, FastAPI | Existing implementation, strong data/AI ecosystem, typed request validation and API performance |
| Web | Next.js 14, React 18, TypeScript | Existing responsive web application, route structure and reusable components |
| API contracts | REST/JSON, Pydantic | Stable shared contracts for web, mobile and desktop |
| Primary database | PostgreSQL 16 | Relational integrity, concurrency, JSONB, indexing and production maturity |
| Compatibility DB | SQLite | Lightweight tests and legacy/local compatibility only |
| Cache | Redis 7 | Shared cache and future coordination primitives; fail-open for cache reads |
| DB access | psycopg 3 connection pool with compatibility wrapper | Bounded connection use across API and worker processes |
| AI provider gateway | Gemini, Groq, Ollama | Free-tier/local inference strategy and provider portability |
| RAG | PostgreSQL FTS plus optional local Ollama embeddings | Keep provenance close to source data; avoid premature search infrastructure |
| Containers | Docker and Docker Compose | Reproducible local stack and service boundaries |
| Mobile packaging | Capacitor wrapper | Reuse the web application and API contracts |
| Desktop packaging | Tauri shell | Lightweight desktop wrapper around shared web experience |
| CI | GitHub Actions | Repeatable backend, frontend, browser and PostgreSQL integration validation |
| Document storage | Filesystem adapter now; S3-compatible later | Local-first operation and a migration path to durable hosted artifacts |

No paid OpenAI API inference is required by the architecture. Provider configuration must fail closed to the approved provider allowlist and must never silently switch to a paid provider.

## 8. Deployment topology

### 8.1 Local-first development

- One Next.js frontend.
- One FastAPI API process.
- One PostgreSQL 16 container.
- One Redis 7 container.
- One current-affairs/automation worker process.
- Local document directory mounted as persistent data.
- Optional local Ollama runtime.
- Environment-specific secrets and synthetic-data controls.

This is a development topology, not a high-availability production topology.

### 8.2 Hosted staging and production target

- HTTPS ingress, TLS, rate limiting and static asset delivery.
- Stateless Next.js and FastAPI replicas.
- Managed PostgreSQL primary with encrypted backups and tested restore/PITR.
- Shared Redis with private networking, authentication, monitoring and an explicit persistence/failover policy.
- Independently scaled workers by job class after durable queue semantics exist.
- Private object storage for source documents and artifacts.
- Centralised structured logs, metrics, traces and alerting.
- Separate dev, test, staging and production credentials, databases, storage roots and queue namespaces.

Do not horizontally scale the current sequential scheduler until duplicate scheduler execution is prevented by durable leases and idempotency.

## 9. Security, privacy, rights and governance

1. All candidate-owned records are scoped by authenticated user ID. Client-supplied user IDs are never authority.
2. Session tokens are stored as hashes; passwords use a strong salted password-hashing scheme.
3. Admin-only acquisition, ingestion, review and operations endpoints require explicit role checks.
4. Cache keys for private data must include tenant scope; sensitive auth/session data is not cached.
5. Job payloads carry explicit tenant/system scope and must be authorised at execution time.
6. Secrets stay in environment-specific secret stores and never appear in logs or generated documents.
7. Source host allowlists, redirect checks, timeouts, payload limits, file validation and rate limits protect ingestion.
8. Rights state is distinct from fetch/extraction state. Public availability does not imply redistribution permission.
9. Preserve immutable source hashes, citations, page numbers, timestamps and generated asset lineage.
10. Every publication and consequential approval is auditable and reversible through versioning.
11. Generated content must be original PrepCompass material; proprietary coaching content is not copied or republished.
12. Candidate data deletion, export, retention and backup policies must be documented before public production.

## 10. Quality and observability

### 10.1 Academic quality

- source authority and freshness;
- claim-to-citation coverage;
- factual correctness and answer defensibility;
- syllabus and paper alignment;
- exam/topic mapping precision and recall;
- extraction completeness and page provenance;
- duplicate and near-duplicate rate;
- difficulty calibration and question ambiguity;
- reading level and instructional completeness;
- rights status and publication state.

### 10.2 Operational health

Track API p50/p95/p99 latency, error rate, DB pool wait and saturation, Redis hit/miss/errors, job age/depth, retry and dead-letter counts, worker heartbeat, provider latency/quotas, source freshness, RAG latency and retrieval evaluation.

A worker process being alive is not proof that its tasks are succeeding. Each workflow needs last-success time, next-run time, duration, result counts, error classification and alert policy.

## 11. Scalability decisions

Start with a modular monolith and independently deployable workers. Scale API and worker pools separately. Use bounded DB pools and calculate total possible connections across replicas and processes. Add PgBouncer, read replicas, partitioning, pgvector or dedicated search only when production measurements show a need.

The target queue design requires durable tasks, transactional outbox, idempotency keys, leases, heartbeats, bounded retries with backoff, dead-letter handling, cancellation and operator replay. A Redis cache does not meet these requirements.

## 12. Product surfaces

### Candidate application
- Home dashboard and daily agenda.
- My Exams, attempt years, eligibility and exam calendar.
- Five-year roadmap, weekly and daily planner.
- Study library, syllabus browser and original materials.
- Daily current affairs, weekly/monthly magazines and exam views.
- PYQ library, question explanations and topic trends.
- Prelims, CSAT, mains, essay, ethics and specialist tests.
- Answer writing and evaluation.
- Revision schedule, flashcards and adaptive learning.
- Diagnostics, progress analytics and readiness.
- Notifications and account/settings.

### Academic Intelligence Control Centre
- Agent registry, capability versions and policy.
- Workflow/task queue, run history, dependencies and retry controls.
- Source health, source snapshots and ingestion exceptions.
- Syllabus and exam-notice proposals.
- Content coverage, quality and provenance reports.
- PYQ extraction/classification exception queues.
- Test-paper quality and answer-key review.
- Provider health, model budgets and failures.
- Database, cache, worker, backup and release health.
- Publication approval, rollback and audit history.

## 13. Release acceptance principles

A component is not operational merely because code or a screen exists. A release must demonstrate:
- real data in candidate screens from the intended database;
- a complete source-to-published-content trace;
- exam-specific mapping and candidate relevance;
- no manual candidate classification;
- robust review of uncertain/high-impact facts;
- durable task recovery after process termination;
- tenant isolation across API, RAG, cache, jobs and exports;
- tested backup and restore;
- representative browser, API, PostgreSQL and load tests;
- documented staging deployment and observable recurring cycles.

## 14. Related authoritative documents

- [Low-Level Design](LOW_LEVEL_DESIGN.md)
- [Implementation Gap Analysis](IMPLEMENTATION_GAP_ANALYSIS.md)
- [Agentic Academic Operations](AGENTIC_ACADEMIC_OPERATIONS.md)
- [Release Database Population Runbook](RELEASE_DATABASE_POPULATION_RUNBOOK.md)
- [Environment Separation](ENVIRONMENT_SEPARATION.md)
- [Release Operations Runbook](RELEASE_OPERATIONS_RUNBOOK.md)

Older design and phase documents remain historical evidence or focused subsystem references. Where their target descriptions conflict with this HLD, this HLD is authoritative; where their implementation evidence is useful, retain it and reconcile it in the gap analysis.
