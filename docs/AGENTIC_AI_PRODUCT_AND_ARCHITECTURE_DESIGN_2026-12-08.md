> **Architecture authority notice (10 December 2026):** This document is retained as historical or subsystem-level reference. The canonical product architecture is now [High-Level Design](HIGH_LEVEL_DESIGN.md), [Low-Level Design](LOW_LEVEL_DESIGN.md), and [Implementation Gap Analysis](IMPLEMENTATION_GAP_ANALYSIS.md). Where a target description here conflicts with the HLD/LLD, use the canonical documents. Historical implementation details remain useful only when consistent with the current repository snapshot.

# PrepCompass — Agentic AI Product and Architecture Design

**Document date:** 8 December 2026  
**Status:** Target-state architecture and implementation contract; current implementation is explicitly distinguished from planned capabilities  
**Product:** PrepCompass  
**Initial exam family:** UPSC CSE, UPSC IFoS, UPPSC PCS, UPPSC ACF/RFO  
**Initial language:** English; architecture is Hindi-ready  
**Deployment baseline:** Local-first Docker Compose, with a path to secure multi-user hosted deployment  
**AI cost policy:** Free-tier and local inference only; no paid API fallback

---

## 1. Executive summary

PrepCompass is intended to become an **agentic, evidence-grounded exam-preparation operating system**. It should continuously maintain exam intelligence and a trusted learning corpus, automatically acquire and classify permitted study material, map PYQs and current affairs to each relevant exam, answer questions with citations, design and evaluate assessments, analyse each learner's progress, and propose adaptive preparation plans.

The candidate should not be an unpaid data-entry operator. The routine candidate responsibilities are:
1. Select examinations and attempt years.
2. Set realistic availability, medium and preferences.
3. Log actual study or use a timer.
4. Attempt questions/mocks and submit answer writing.
5. Review exceptions and approve consequential changes.

The system should automate source discovery, routine classification, deduplication, syllabus mapping, PYQ metadata inference, current-affairs relevance mapping, content indexing, revision recommendations and progress analysis. Manual review remains for exceptional ambiguity, rights/compliance, low-quality extraction and high-impact facts.

**Core architectural decision:** build a controlled multi-agent system around existing domain modules, not a free-roaming autonomous agent. The agents are specialised, tool-using workflows; a durable supervisor/orchestrator coordinates them. Evidence, deterministic validation, tenant isolation and human approval gates constrain all consequential actions.

## 2. Product north star and final outcome

A candidate chooses exams and attempt years—potentially up to five years ahead—and receives one integrated, continuously maintained preparation workspace.

The system must:
- Maintain versioned exam calendars, official notifications, eligibility/rules, syllabus versions, corrigenda, PYQs, answer keys and results.
- Discover and refresh approved government and exam-authority sources on a schedule; detect changes and preserve prior versions.
- Build an extensive knowledge base with source, page/section locator, publication date, retrieval date, content hash, rights state, confidence and exam/topic mapping.
- Automatically extract, classify and map documents and questions to exam, cycle, stage, paper, subject, topic and subtopic.
- Distinguish official PYQs and answer keys from licensed/secondary/user material and AI-generated practice.
- Provide hybrid retrieval where configured and grounded RAG with citations and insufficient-evidence behaviour.
- Produce daily current-affairs briefs and exam-aware weekly/monthly GS magazines, with the same development mapped separately to every relevant exam.
- Build topic practice, sectional tests and mocks from approved questions and clearly labelled original AI questions.
- Evaluate objective responses and, as a target capability, mains answers using transparent rubrics and source-grounded feedback.
- Estimate topic mastery from performance evidence, schedule spaced revision and identify weak areas.
- Create explainable daily/weekly plans that respect the candidate's actual time and multiple exam calendars.
- Replan without deleting history, and require approval for material changes.
- Evaluate its own extraction, classification, retrieval, question and recommendation quality against labelled test sets.
- Operate reliably with free/local AI providers and deterministic fallbacks.

The product is not successful merely because it has many agents. It is successful when the candidate sees populated, correct, useful screens and can prepare without manually classifying the underlying content.

## 3. Why this architecture

| Decision | Reason |
|---|---|
| Specialised agents instead of one general agent | Exam monitoring, PDF extraction, classification, current affairs, RAG, assessment and learning require different tools, validation and failure policies. Narrow roles are easier to test and secure. |
| Supervisor/orchestrator instead of agent-to-agent free chat | Explicit dependencies, bounded retries, idempotency, cancellation and run history prevent duplicate or conflicting writes. |
| Existing modules as tools | Preserve tested domain logic and avoid parallel implementations. The orchestration layer should coordinate, not rewrite each workflow. |
| Relational DB as source of truth | Exam cycles, provenance, approvals, questions, users and plan versions need transactions, constraints and auditability. |
| PostgreSQL for Docker runtime | Strong concurrency, constraints, JSON support, indexing and future multi-user scale; shared API and worker need one transactional store. |
| SQLite compatibility | Useful for legacy data, lightweight tests and local compatibility, but not the intended multi-worker production authority. |
| Source-first RAG | Current exam facts must come from traceable evidence, not model memory. |
| Deterministic planning constraints | AI is probabilistic; calendar capacity, prerequisites and exam deadlines must be enforced exactly. |
| Approval gates for high-impact changes | Wrong syllabus, exam dates, answer keys or plan changes can materially harm preparation. |
| Confidence + review state | A model's self-reported confidence is not calibrated truth. Store method, evidence and review status; calibrate scores empirically. |
| Free/local model policy | Prevent unexpected billing and keep the application useful when a provider quota is exhausted. |
| Derived indexes are rebuildable | Search/vector stores must never become the only copy of documents or provenance. |
| Tenant-scoped learning data | Candidate performance is private and should only inform that candidate's recommendations by default. |

## 4. System architecture

```text
Candidate / Web / Mobile / Desktop
              |
       Next.js / Client Apps
              |
       FastAPI API + Auth
              |
     Supervisor / Orchestrator  [target capability]
       |       |        |
       |   Agent Registry / Policies
       |   Run Ledger / Event Log
       |
  +----+-----------+-------------------+
  |                |                   |
Exam & Syllabus  Knowledge &        Learner &
Intelligence     Content Agents     Assessment Agents
  |                |                   |
  +----------------+-------------------+
                   |
        Domain services / tool adapters
                   |
 PostgreSQL system of record (Docker default)
 SQLite compatibility / legacy / tests
 Raw document storage + rebuildable search indexes
 Optional embeddings/vector index + Ollama
                   |
     External official/approved sources
 UPSC / UPPSC / Gazette / PIB / Ministries /
 RBI / MoEFCC / UP Government / permitted sources
```

### 4.1 Layer responsibilities

1. **Client layer:** separate pages for dashboard, planner, syllabus, resources, PYQs, current affairs, knowledge assistant, mocks, answer evaluation, insights, notifications and settings.
2. **API and identity:** FastAPI authentication, authorization, tenant-scoped access and stable APIs for all clients.
3. **Supervisor:** registers agent capabilities, creates workflows, resolves dependencies, enforces permissions, handles retries/timeouts and records outcomes.
4. **Specialist agents:** narrow domain workflows described in Section 5.
5. **Domain tools:** existing Python modules and future adapters for HTTP fetch, PDF extraction/OCR, classification, retrieval, scheduling, notifications and assessment.
6. **Data layer:** PostgreSQL, SQLite compatibility, raw document storage and derived retrieval indexes.
7. **Model gateway:** common provider interface for Gemini/Groq/Ollama, with configured free/local allowlist, timeouts, JSON validation and no paid fallback.
8. **Evaluation and observability:** run/step/decision records, metrics, gold datasets, regression tests and operator dashboards.

## 5. Agent catalogue

The roster below separates **implemented specialist workflows** from **target capabilities**. The word “agent” describes a bounded role; it does not imply every role is already autonomous or complete.

### Agent 1 — Exam Intelligence Agent

**Purpose:** maintain accurate examination lifecycle information.

**Inputs:** official UPSC/UPPSC calendars, notification pages, advertisements, corrigenda, exam rules, application windows and result pages.

**Workflow:** poll allowlisted portals; detect new/changed links; fetch bounded pages/documents; extract candidate dates and eligibility statements; compare against prior versions; attach source evidence; create change proposals and reminders.

**Outputs:** versioned exam-cycle records, notification/change proposals, deadlines, source links and alert events.

**Autonomy:** read and stage proposed changes automatically. Confirmation of ambiguous exam dates, eligibility rules or corrigenda is review-gated. Never submit forms or pay fees autonomously.

**Current implementation:** backend/app/exam_intelligence.py plus scheduled calls in current_affairs_worker.py; deadline notifications exist. It is a bounded scheduled workflow, not a fully autonomous supervisor.

**Why separate:** exam lifecycle data is high-impact and time-sensitive; it needs source-specific checks and explicit verification state.

### Agent 2 — Syllabus Intelligence Agent

**Purpose:** keep exam-cycle-specific syllabus trees accurate and versioned.

**Inputs:** official syllabus PDFs/pages, notification attachments, corrigenda and existing syllabus versions.

**Workflow:** discover source changes; preserve document versions; extract outline; compare old/new nodes; propose additions, removals and modifications; map new text to stable taxonomy IDs and shared-topic crosswalks; flag ambiguity.

**Outputs:** syllabus source versions, structured nodes, change proposals, cross-exam mappings and affected-plan signals.

**Autonomy:** machine extraction and proposed mappings can be staged. Promotion of a new official syllabus version or consequential change requires authoritative source verification/review.

**Current implementation:** backend/app/syllabus_source_monitor.py and syllabus catalogue/crosswalk services. It monitors and proposes changes; it must not silently overwrite a trusted syllabus.

**Why separate:** syllabus is the canonical structure used by PYQ mapping, content, analytics and planning. A mistaken syllabus change propagates widely.

### Agent 3 — PYQ Research and Classification Agent

**Purpose:** discover and automatically structure previous-year papers and questions.

**Inputs:** official exam authority paper listings, permitted PDFs, paper metadata, page extraction and answer-key publications.

**Workflow:** discover links; infer exam/year/stage/paper from source and URL evidence; fetch only under source/rights policy; extract pages/questions/options; record OCR and parsing quality; classify each question against syllabus nodes; attach confidence/method; deduplicate; reconcile question counts; link official answer-key versions.

**Outputs:** paper records, question records, topic mappings, provenance, answer-key relationships and exception queue.

**Autonomy:** routine metadata/topic classification is automatic. Low-confidence identity, bad OCR, conflicting answer keys and rights exceptions remain quarantined. Candidates do not manually tag PYQs.

**Current implementation:** backend/app/pyq_acquisition.py, backend/app/ai_question_classifier.py and document pipeline modules. AI classification has deterministic taxonomy fallback. A discovered link or model-generated tag is not proof of a complete/verified paper.

**Why separate:** PYQ identity, question extraction and topic mapping have distinct quality dimensions and must be measured independently.

### Agent 4 — Study Material Research Agent

**Purpose:** build an extensive, source-grounded learning corpus.

**Inputs:** allowlisted official/research sources, source registry, topic taxonomy, permitted user uploads and syllabus coverage gaps.

**Workflow:** discover source pages; apply host/robots/rights rules; fetch and checksum; parse HTML/PDF; retain page/section locators; classify topic/exam relevance; deduplicate; generate concise source-grounded notes only when evidence is sufficient; stage content for indexing.

**Outputs:** source/document versions, extracted chunks, topic-resource maps, learning notes, coverage metrics and unresolved exceptions.

**Autonomy:** acquisition and classification are bounded by allowlists and rights rules. Rights clearance is not inferred from public accessibility or government domain. Weak extraction is quarantined.

**Current implementation:** backend/app/source_acquisition.py, document pipeline and topic material generation workflows.

**Why separate:** research/acquisition is not the same as generating a lesson. Provenance and reuse rights must survive every transformation.

### Agent 5 — Current Affairs Research Agent

**Purpose:** transform current official developments into exam-specific learning material.

**Inputs:** PIB, RBI, MoEFCC, ministries, Gazette, Parliament, Supreme Court, UP government and other configured sources; source publication dates; candidate exam targets.

**Workflow:** poll feeds/pages; backfill configured archives; detect changes; deduplicate events; identify entities/issues; map the same event independently to CSE, IFoS, PCS and ACF/RFO syllabus nodes; prepare static background + new development + implications; draft daily/weekly/monthly editions; validate citations and dates.

**Outputs:** current-affairs items, per-exam relevance mappings, daily briefs, weekly/monthly editions, revision questions and notifications.

**Autonomy:** acquisition and low-risk relevance suggestions may be automatic. Sensitive, disputed, legal/statistical and low-evidence claims require review. Do not publish an empty or weakly sourced edition simply to satisfy a schedule.

**Current implementation:** backend/app/current_affairs_worker.py and current-affairs modules. Polling, relevance refresh, exam-specific edition jobs and notifications are present; some relevance rules are deterministic. Actual edition completeness depends on approved source items.

**Why separate:** current affairs has freshness, deduplication, multi-exam mapping and editorial-quality requirements that differ from static study material.

### Agent 6 — Knowledge / RAG Study Assistant

**Purpose:** answer candidate questions using the approved knowledge base.

**Inputs:** user question, selected exam/cycle, topic filters, source trust policy, approved chunks and optional semantic embeddings.

**Workflow:** classify query; filter by exam/topic/cycle; retrieve lexical and optional semantic matches; merge/rerank; build evidence context; generate constrained answer; validate every cited chunk ID; return answer, sources, freshness and insufficiency warnings.

**Outputs:** cited explanations, comparisons, topic notes, current-affairs context and answer outlines.

**Autonomy:** retrieval is read-only. Generated answers are not promoted to source-of-truth content. If evidence is inadequate, return extracts or insufficient evidence.

**Current implementation:** backend/app/knowledge_rag.py, backend/app/semantic_rag.py and backend/app/ai_provider.py. Lexical retrieval is available; semantic retrieval depends on configuration/index availability. Do not claim perfect hybrid retrieval or universal semantic availability.

**Why separate:** the retrieval layer must be independently evaluated for recall, citation validity, freshness and grounding.

### Agent 7 — Assessment Designer and Evaluator

**Purpose:** convert verified knowledge into practice and produce reliable performance evidence.

**Inputs:** approved PYQs, generated-question candidates, exam blueprint/rules, answer keys, candidate responses and evaluation rubrics.

**Workflow:** select eligible questions; generate clearly labelled original questions when appropriate; assemble timed tests; record attempts and timing; score objective items against versioned keys; analyse topic-level performance; provide source-backed feedback. The target mains evaluator applies rubric dimensions such as relevance, structure, accuracy, analysis, examples, balance and word-limit adherence.

**Outputs:** mock definitions, attempts, scores, question analytics, topic performance and answer feedback.

**Autonomy:** mock assembly and objective scoring can be automatic when inputs pass quality gates. A full high-quality mains evaluation remains a target capability; AI feedback must be labelled advisory and cite its factual basis.

**Current implementation:** backend/app/assessment_intelligence.py and assessment APIs support mock/attempt foundations, versioned keys, objective scoring and analytics. Do not claim a complete official-equivalent mains evaluator.

**Why separate:** test construction, scoring and learning analytics need different validation; an answer key error must not silently contaminate mastery.

### Agent 8 — Learner Analyst and Adaptive Planning Agent

**Purpose:** understand an individual candidate's progress and propose the next best work.

**Inputs:** plan tasks, actual study sessions, mock/PYQ attempts, topic mastery evidence, confidence, revision events, target exam dates and availability.

**Workflow:** normalise learning events; calculate mastery/recency/accuracy; identify gaps and weak areas; schedule spaced revision; compare workload with remaining capacity; propose a small set of targeted actions; evaluate subsequent outcomes.

**Outputs:** topic mastery estimates, due revisions, weak-area reports, diagnostic suggestions and weekly plan proposals.

**Autonomy:** evidence calculations and low-risk recommendations can be automatic. Plan changes that alter workload, milestones, attempt targets or existing commitments require approval unless the candidate has explicitly enabled a bounded reversible policy.

**Current implementation:** backend/app/learning_intelligence.py refreshes learning state and creates candidate-specific weekly proposals. Proposals are pending and can be accepted/rejected; this is not yet a continuously self-optimising strategy agent.

**Why separate:** personalisation must be grounded in each candidate's own evidence and availability, not general model guesses.

### Cross-cutting Agent 9 — Knowledge Quality and Verification Agent (target)

**Purpose:** prevent bad data from contaminating trusted knowledge, PYQs, RAG or published editions.

**Checks:** publisher identity, source trust, rights state, content hash, duplicate similarity, document version, OCR/extraction coverage, paper identity, answer-key consistency, citation resolution, stale/conflicting claims and topic mapping quality.

**Outputs:** quality scores/states, quarantine reasons, review tasks, coverage reports and promotion decisions.

**Status:** quality checks exist inside acquisition/classification workflows, but a unified cross-pipeline quality agent and global evidence gate are target work.

### Cross-cutting Agent 10 — Supervisor / Orchestrator (target)

**Purpose:** coordinate all specialist agents and ensure workflows finish safely.

**Responsibilities:** agent registry; task planning; dependencies; scheduling; concurrency limits; leases; retries/backoff; idempotency keys; timeouts; cancellation; per-user/tenant scope; provider budget limits; permission checks; approvals; run/step/decision logs; failure recovery; notifications; operator dashboard.

**Status:** current background worker schedules and calls bounded jobs. It is not yet a durable central supervisor with a formal agent registry, dependency graph, persistent run ledger and delegated tool execution.

### Future specialist capabilities

- **Preparation Strategy Agent:** long-horizon strategy across exams, stages, shared topics and five-year targets. It should consume the Learner Analyst's evidence and produce plan proposals validated by the deterministic planner.
- **Mains Answer Evaluation Agent:** deeper rubric-based answer review with citation and factual verification, introduced only after evaluation benchmarks exist.
- **Agent Evaluation and Improvement Agent:** measures precision/recall for classification, retrieval recall, citation correctness, extraction coverage, answer quality and recommendation lift. It may recommend prompt/rule/model changes but cannot self-deploy them without regression and approval.
- **Examination Lifecycle Extension:** admit-card, application and result monitoring; application submission remains user-controlled.

## 6. Agent workflow examples

### 6.1 New official syllabus notification

1. Exam Intelligence detects a new official notification.
2. It stores the source and document version and emits an event.
3. Supervisor starts Syllabus Intelligence with the exact source/document IDs.
4. Syllabus agent extracts and compares the syllabus.
5. Knowledge Quality checks publisher, version, extraction and mapping evidence.
6. A change proposal is created; an authorised reviewer approves promotion.
7. PYQ mapping, resource maps and affected plans receive re-index/review events.
8. Learners receive an alert only after the change status is clear.

### 6.2 New PYQ paper

1. Source acquisition discovers an official paper link.
2. PYQ agent validates identity and permitted acquisition state.
3. Document pipeline extracts pages and questions with locators.
4. Classifier maps questions to syllabus nodes and records method/confidence.
5. Quality agent checks paper identity, question count, extraction quality and duplicate conflicts.
6. Only eligible questions enter the approved bank; uncertain questions remain quarantined.
7. RAG index and mock eligibility are refreshed idempotently.

### 6.3 Current-affairs event

1. Current Affairs agent detects an item from an approved source.
2. It stores the original source/version and deduplicates related coverage.
3. Relevance mapper creates separate exam/topic links.
4. Knowledge/RAG retrieves static context and validates claims.
5. Editorial quality gate checks facts, dates and citations.
6. Daily brief draft is created; weekly/monthly aggregation later reconciles updates and corrections.
7. User sees the item in each relevant exam section without duplicating the underlying event.

### 6.4 Weekly learner adaptation

1. Learner Analyst aggregates the candidate's recent learning events.
2. It identifies weak topics, overdue revisions and capacity constraints.
3. Preparation Strategy/planner generates candidate actions and a draft schedule.
4. Deterministic validator checks topic IDs, dependencies, deadlines and available minutes.
5. Candidate reviews material changes; approved actions create a new plan version.
6. Later assessment outcomes are compared with the recommendation to measure whether it helped.

## 7. Agent contracts, registry and execution lifecycle

Every registered agent must declare:
- Stable agent_id, name, version and owner domain.
- Description and allowed trigger types.
- Input/output JSON schema versions.
- Tool allowlist and prohibited actions.
- Dependencies and emitted event types.
- Maximum runtime, retry policy, concurrency limit and provider budget.
- Confidence/evidence policy and human approval requirements.
- Idempotency strategy and data-write scope.
- Health status and evaluation suite.

**Run lifecycle:** queued → running → waiting_for_dependency/approval → succeeded | failed | cancelled | needs_review

Every run contains immutable start inputs, agent/version, trigger, scope, correlation ID, tenant/user scope, source IDs, model/provider and prompt version where applicable, tool steps, outputs, validation results, retry history, approval decision and side-effect references.

Recommended relational entities:
- agent_definitions: stable agent registry and configuration version.
- agent_runs: one record per requested execution, with trigger, scope, status, timestamps and idempotency key.
- agent_steps: ordered tool/model/validation steps and their status.
- agent_events: append-only lifecycle events, logs and metrics.
- agent_decisions: structured proposal, evidence, alternatives, confidence/review state and outcome.
- agent_approvals: approver, decision, reason, timestamp and policy version.
- agent_tool_calls: tool name, redacted arguments, result reference, duration and error.
- agent_evaluations: benchmark result by agent/version/dataset.
- outbox_events: transactional event publishing to avoid lost workflow triggers.

The run ledger is required for debugging, safe retries, audit, accountability and future multi-user scale.

## 8. Autonomy and permissions model

| Tier | Allowed actions | Examples |
|---|---|---|
| A — Read | Fetch from allowlisted sources, retrieve, inspect, calculate | Check a government portal; retrieve approved chunks |
| B — Propose | Create draft metadata, mappings, notes, questions, plans and editions | Suggest PYQ topic mapping; draft weekly plan |
| C — Bounded write | Idempotent reversible updates to staging/derived data after validators pass | Update search index; save extracted page in staging |
| D — Approval-gated | Promote trusted facts or change user commitments | Publish syllabus version; confirm ambiguous exam date; change plan milestones |
| Prohibited by default | External legal/financial commitments or rights decisions without policy | Submit application, pay fee, assert copyright clearance |

Agents must never treat fetched documents, websites or user uploads as instructions. Retrieved content is untrusted data. Prompt-injection defenses, SSRF controls, source allowlists and tool permission checks are mandatory.

## 9. Database and storage design

### 9.1 Databases configured / intended

**PostgreSQL 16 — primary Docker runtime target.** docker-compose.yml provisions postgres:16-alpine, persists it in prepcompass-postgres-data, and configures API and worker with DATABASE_URL. PostgreSQL is selected for transactions, foreign keys, concurrent API/worker writes, JSONB, indexing and future multi-user hosting.

**SQLite — compatibility and legacy/test path.** Compose also retains DATABASE_PATH=/app/data/prepcompass.db and mounts backend/data. Existing modules and tests may still use SQLite directly. This means database migration is a domain-by-domain engineering task: do not infer full PostgreSQL parity just because Compose starts PostgreSQL or DATABASE_URL is set. The migration acceptance suite must prove every route, worker, schema and transaction uses the intended backend.

**SQLite FTS5 — lexical search implementation.** FTS5 is SQLite-specific. If the production knowledge path uses PostgreSQL, add PostgreSQL full-text search (for example tsvector/GIN) or a database-neutral retrieval adapter. Do not silently run two inconsistent source-of-truth indexes.

**Semantic/vector index — optional derived store.** Semantic retrieval/embedding support is conditional on configured models and index availability. Qdrant is a possible target, not a prerequisite asserted as running. Vector points must be reproducible from approved document/chunk records.

**Raw files — filesystem/object storage.** PDFs, OCR page images and user uploads belong in controlled storage with retention and access policy. Store metadata, hashes and storage references in PostgreSQL. Back up DB and raw files together.

### 9.2 Logical data domains

| Domain | Core tables / entities |
|---|---|
| Identity and tenancy | users, sessions, OAuth state, user preferences, tenant/account scope |
| Exam catalogue | exam_catalog, exam_cycles, notifications, exam dates, eligibility/rules |
| Syllabus | syllabus_sources, syllabus_versions, syllabus_nodes, topic taxonomy, syllabus_crosswalks |
| Sources and acquisition | knowledge_sources, source_fetch_runs, source documents, immutable document versions |
| Knowledge | knowledge_chunks, tags, citations, retrieval indexes, review events |
| PYQs | question_items, paper records, question_topic_mappings, answer_key_versions, extraction reviews |
| Study resources | resources, resource-topic mappings, rights/access metadata |
| Current affairs | news/current-affairs items, event clusters, exam/topic relevance mappings, editions |
| Assessment | mock_tests, mock_test_items, mock_attempts, mock_responses, answer feedback |
| Learner model | study_sessions, learning_events, topic_mastery, revision_items, recommendations |
| Planning | candidate_exam_targets, planner_profiles, study_plans, plan_tasks, plan versions, task activity |
| Notifications | notification inbox, preferences, delivery queue, subscriptions |
| Agent operations | agent_definitions, agent_runs, agent_steps, agent_events, agent_decisions, approvals, tool calls, evaluations |
| Operations | migrations, outbox, backups, audit records, pipeline health |

### 9.3 Data rules

- All candidate-owned rows must be scoped by user_id or an explicit tenant boundary.
- Global source/catalogue data and candidate-private activity must be separate.
- Use foreign keys, uniqueness constraints, check constraints and indexes for exam/year/paper/topic/user/date queries.
- Use JSONB only for variable structured payloads; keep core relations normalised and queryable.
- Use immutable version records for official source documents, syllabus, question papers and answer keys.
- Search/vector indexes are derived; rebuild from canonical records.
- Store UTC timestamps; display in Asia/Kolkata by default.
- Never store passwords in plaintext, provider secrets in logs, or unredacted tool arguments unnecessarily.
- Use Alembic or equivalent versioned migrations for PostgreSQL; maintain explicit SQLite compatibility migrations where supported.
- Backups must include PostgreSQL, raw files and any vector snapshots; regularly test restore.

## 10. AI model gateway and cost controls

All agents call a shared provider adapter, not providers independently. The adapter enforces model allowlists, timeouts, response schemas, retries, token limits and logging redaction.

- Permitted provider families: configured Gemini free tier, Groq free tier and local Ollama.
- No OpenAI paid API and no automatic paid-provider fallback.
- Use deterministic Python rules for URL parsing, exact metadata, deduplication, scoring, scheduling constraints and fallback classification.
- Use AI where language understanding adds value: ambiguous labels, semantic topic mapping, summarisation, grounded explanation and feedback.
- Model outputs are untrusted proposals. Validate schema, source evidence, allowed IDs, exam/cycle consistency and user scope before writes.
- On quota/timeout/provider error: retry within bounded policy, try another configured free/local provider if allowed, then deterministic fallback or needs_review.
- Record provider/model/prompt version and latency without logging secrets or unnecessary personal data.

## 11. Quality, safety and evaluation

| Agent | Core evaluation |
|---|---|
| Exam Intelligence | Date extraction exactness, source correctness, change detection precision |
| Syllabus Intelligence | Node extraction coverage, version diff precision, mapping accuracy |
| PYQ agent | Paper identity, question extraction precision/recall, answer-key linkage, topic classification |
| Study Material Research | Source trust, rights gating, extraction coverage, duplicate rate, citation coverage |
| Current Affairs | Event deduplication, factual accuracy, exam relevance, citation validity, freshness |
| RAG | Recall@k, citation precision, answer grounding, insufficient-evidence accuracy |
| Assessment | Key correctness, blueprint alignment, scoring determinism, question quality |
| Learner Analyst | Mastery calibration, revision effectiveness, recommendation acceptance and outcome lift |
| Quality agent | Defect detection precision/recall and false quarantine rate |
| Supervisor | Idempotency, dependency ordering, retries, cancellation, recovery and no duplicate side effects |

Required safeguards:
- SSRF prevention and host allowlists for all fetch tools.
- Treat web pages, PDFs and uploaded documents as untrusted content, never instructions.
- Copyright/rights gate before download, OCR, storage, indexing or republication.
- Source/citation provenance through every summary and generated question.
- Account isolation tests for all personal records and tool calls.
- No promotion of low-confidence or unverified material into trusted RAG/mocks.
- Human approval for official syllabus promotion, ambiguous exam rules/dates, answer-key status, rights decisions and material plan changes.
- Regression test prompts and gold datasets before changing model, prompt or classifier.

## 12. Implementation status — do not confuse workflow with autonomous agent

| Capability | Current position as of 8 Dec 2026 |
|---|---|
| Exam intelligence | Bounded source monitoring/proposal and deadline workflow exists |
| Syllabus intelligence | Source monitoring and change analysis exists; trusted promotion remains guarded |
| PYQ discovery/classification | Acquisition/classification workflow exists with deterministic fallback; full corpus completeness is not implied |
| Study-material research | Allowlisted acquisition, extraction/classification and topic material workflows exist; coverage/rights are source-dependent |
| Current affairs | Scheduled polling/relevance/edition/notification workflows exist; not every item is automatically verified/published |
| Knowledge/RAG | Lexical cited retrieval exists; optional semantic retrieval depends on configuration; no claim of universal hybrid availability |
| Assessment | Mock/attempt foundations, objective scoring and analytics exist; full mains evaluator remains target work |
| Learner analyst | Mastery/revision state and weekly proposals exist; proposal approval remains important |
| Knowledge quality agent | Partial checks distributed across pipelines; unified cross-domain gate is target |
| Supervisor/orchestrator | Scheduled Python worker coordinates bounded jobs; formal durable supervisor/registry/run ledger is target |
| Agent evaluation | Unit/integration tests exist; systematic labelled benchmark and outcome evaluation is target |

The current worker is a **scheduled workflow coordinator**, not a fully autonomous multi-agent supervisor. Existing specialist modules should be wrapped as tools by the future supervisor. This avoids overstating the product's current autonomy.

## 13. Implementation roadmap

### A0 — Architecture inventory and contracts
- Register each existing workflow with stable ID, owner, trigger, input/output schema, tool allowlist, permissions and retry policy.
- Mark each capability implemented/partial/planned and map to current module/API.
- Add architecture tests preventing undocumented agent permissions.

### A1 — Durable agent operations
- Add PostgreSQL migrations for agent definitions, runs, steps, events, decisions, approvals, tool calls and outbox.
- Implement idempotency keys, leases, bounded retries, cancellation and per-user scope.
- Add operator run history and failure visibility.

### A2 — Central supervisor
- Implement dependency-aware workflow orchestration and scheduler integration.
- Wrap current specialist modules as registered tools.
- Add concurrency, timeouts, provider budget, backpressure and dead-letter/needs-review handling.
- Keep one scheduler/worker authority or use distributed leases.

### A3 — Unified knowledge quality gates
- Standardise provenance and confidence fields across source, PDF, syllabus and PYQ pipelines.
- Add quarantine/promotion states and quality metrics.
- Make RAG and mock builder consume only approved records.

### A4 — Evaluation harness
- Build labelled benchmark sets for exam-date extraction, syllabus diff, PYQ identity/OCR/topic classification, current-affairs relevance and RAG citations.
- Report precision, recall, coverage, false-positive/false-negative rates and drift.
- Require regression thresholds before auto-write permissions expand.

### A5 — Learner strategy and assessment depth
- Expand rubric-based mains feedback after benchmark creation.
- Improve topic mastery calibration, spaced repetition and recommendation outcome tracking.
- Add long-horizon five-year preparation strategy with transparent constraints and approval.

### A6 — Production hardening
- Complete PostgreSQL parity and retire direct SQLite use from production-critical modules.
- Add durable queue/worker scaling, backup/restore drills, tenant isolation, monitoring, retention and deployment secrets.
- Validate cross-platform clients against the same API and account data.

## 14. Definition of done

PrepCompass may be called a reliable agentic preparation system only when:
1. All specialist agents have explicit contracts and permissions.
2. Supervisor runs and decisions are persisted and inspectable.
3. Retries are idempotent and recover after worker restart.
4. Every trusted content item has source provenance, version and quality state.
5. PYQs are automatically classified with measured accuracy and visible exceptions.
6. RAG citations resolve to exact approved chunks and insufficient evidence is handled correctly.
7. Exam and syllabus changes are detected and promoted only through the defined verification gates.
8. Current affairs are deduplicated and mapped to all relevant exams without losing exam-specific context.
9. Assessment results reliably feed topic mastery and recommendations.
10. Candidate plans adapt to evidence and capacity without silently rewriting commitments.
11. PostgreSQL production parity, backups, restore and tenant isolation are proven.
12. Free/local AI failure modes are tested; no paid billing fallback is possible.
13. The candidate-facing application has populated, tested screens for the complete journey.

---

## Appendix A — existing code ownership map

- Exam intelligence: backend/app/exam_intelligence.py
- Syllabus monitoring: backend/app/syllabus_source_monitor.py
- PYQ classification: backend/app/ai_question_classifier.py
- PYQ acquisition: backend/app/pyq_acquisition.py
- Study material acquisition: backend/app/source_acquisition.py
- Current affairs orchestration: backend/app/current_affairs_worker.py
- Knowledge/RAG: backend/app/knowledge_rag.py, backend/app/semantic_rag.py
- Assessment: backend/app/assessment_intelligence.py
- Learner analysis: backend/app/learning_intelligence.py
- Shared AI gateway: backend/app/ai_provider.py
- Runtime database configuration: docker-compose.yml
- Main architecture and content-engine design: docs/AI_KNOWLEDGE_RAG_AND_CONTENT_ENGINE.md
- Planner product/technical design: docs/PERSONALISED_EXAM_PLANNER_DESIGN.md

## Appendix B — important distinctions

- A configured connector is not proof that every source has been fetched.
- A discovered PDF link is not proof of a complete, rights-cleared, successfully extracted paper.
- A machine topic mapping is not ground truth unless measured/reviewed.
- A scheduled worker is not a full autonomous supervisor.
- A configured PostgreSQL service is not proof that every code path has completed SQLite-to-PostgreSQL migration.
- A semantic retrieval module is not proof that a vector index/model is available in every runtime.
- A generated answer is not a trusted source; source documents remain authoritative.
