> **Architecture authority notice (10 December 2026):** This document is retained as historical or subsystem-level reference. The canonical product architecture is now [High-Level Design](HIGH_LEVEL_DESIGN.md), [Low-Level Design](LOW_LEVEL_DESIGN.md), and [Implementation Gap Analysis](IMPLEMENTATION_GAP_ANALYSIS.md). Where a target description here conflicts with the HLD/LLD, use the canonical documents. Historical implementation details remain useful only when consistent with the current repository snapshot.

# Agentic Academic Operations for PrepCompass

## Purpose

PrepCompass should operate as a continuously improving academic service. It should discover authoritative changes, assess their relevance to each exam, improve its original learning resources, generate defensible practice material, keep candidate schedules current, and show evidence for every consequential update.

This document distinguishes capabilities already present in the repository from the target operating model. A scheduled worker is useful automation, but it is not by itself a complete autonomous agent platform.

## Existing foundations in the repository

The current `backend/app/current_affairs_worker.py` already runs recurring cycles for:

- Current-affairs feed polling, archive backfill and exam relevance refresh.
- Official exam-notice and syllabus-source monitoring.
- Syllabus document versioning and AI change proposals.
- PYQ source discovery, paper metadata mapping and AI topic classification.
- Official-source acquisition, source classification and permitted PDF extraction.
- Knowledge-index refreshes.
- Source-grounded topic-note generation and evidence-grounded practice-set generation.
- Exam-specific daily catch-up, weekly and monthly current-affairs editions.
- Deadline, progress and notification delivery jobs.

The topic-note and practice generators already require independent source evidence, retain citation metadata, fingerprint their evidence inputs and avoid treating generated practice questions as official PYQs. The original-material loader validates manifest paths, canonical topic IDs and registered source IDs.

These are meaningful autonomous building blocks. The worker is currently a single scheduled process with sequential task execution and per-task intervals. That does not yet provide a durable distributed job queue, agent-level budgets, explicit task leases, cross-agent dependency orchestration, adaptive prioritisation, comprehensive quality evaluation, or a complete operational control plane. A process restart can interrupt work between cycles; the worker's job history is not equivalent to a durable queue with leases and recovery.

## Target architecture

### 1. Academic Operations Orchestrator

One orchestrator owns the workflow, not the academic judgement. It should:

- Receive scheduled triggers, official-source change events, new PYQ documents, syllabus coverage gaps and quality regressions.
- Create durable, idempotent work items with an explicit exam, syllabus version, source snapshot and task type.
- Prioritise work by exam relevance, urgency, evidence confidence and candidate impact.
- Dispatch bounded tasks to specialist agents and track dependencies.
- Enforce provider budgets, retry limits, deadlines and concurrency limits.
- Record inputs, outputs, model/provider, evidence IDs, validation results and publication decisions.
- Resume expired or failed work safely after process restart.

The orchestrator should not make unsupported factual decisions or silently approve high-impact changes.

### 2. Specialist agents

| Agent | Responsibilities | Typical triggers |
|---|---|---|
| Exam calendar agent | Discover notices, dates, corrigenda, eligibility and application windows; compare official versions; identify affected candidate plans | Daily official-source check; source change |
| Syllabus intelligence agent | Compare syllabus versions, detect changed or newly added topics, map changes to canonical taxonomy and exam cycles | Official document version change |
| Study material agent | Identify coverage gaps, update facts and examples, draft original notes, revision sheets and answer frameworks | Syllabus gap; new verified evidence; content review due |
| Current-affairs agent | Discover, deduplicate, verify, classify and map developments to multiple exams and topics | Feed/archive poll; new official release |
| PYQ intelligence agent | Discover official papers, extract questions, classify subject/topic/stage, compare classification confidence and identify recurring themes | New paper; extraction backlog |
| Test and assessment agent | Generate original topic tests, full-length mock blueprints, explanations and answer keys from approved evidence | Coverage threshold met; test cycle due |
| Quality assurance agent | Validate citations, answer defensibility, duplicate questions, syllabus alignment, freshness, reading level and factual consistency | Any proposed content or schedule change |
| Coverage and curriculum agent | Compare the versioned syllabus against materials, questions and revision resources; rank missing areas | Daily/weekly coverage scan |
| Candidate impact agent | Recalculate plans, revision tasks and notifications when verified exam dates or syllabus requirements change | Approved exam-calendar or syllabus update |

### 3. Versioned academic knowledge base

Every material object should carry:

- Stable content ID and version.
- Exam ID, exam cycle, stage, paper and canonical topic IDs.
- Source IDs, exact source URLs, publisher, publication/update date and page/section locator where available.
- Evidence fingerprint and retrieval timestamp.
- AI provider/model and generation timestamp where AI was used.
- Confidence and validation results.
- Status: discovered, extracted, classified, draft, validated, published, superseded or rejected.
- Supersession link to the previous version.

The same current-affairs item may map to several exams, but its relevance rationale and presentation can differ by exam. The underlying source record should remain deduplicated.

### 4. Publish gates

**Automatic publication is appropriate** for low-risk, deterministic updates after checks pass: deduplication, canonical mapping above a confidence threshold, source metadata refresh, generated revision drafts with validated citations, and practice items that pass all quality checks.

**A review proposal is required** for disputed official notices, conflicting dates, syllabus interpretation, low-confidence classifications, uncertain legal or statistical claims, and answer keys with more than one plausible answer.

**Never silently publish** a generated question as a PYQ, a model-inferred exam date as an official date, or a syllabus change without an authoritative source and version trail.

### 5. Quality gates

At minimum, content and test publication should require:

1. Source authority and permitted-use checks.
2. Exact evidence citations; no unsupported factual claims.
3. Canonical topic and exam-cycle mapping.
4. Freshness checks for time-sensitive figures, schemes, laws and policies.
5. Duplicate and near-duplicate checks.
6. Question schema, option uniqueness and answer-index validation.
7. Independent answer defensibility checks for generated questions.
8. Exam-pattern checks against the active official notification.
9. Human-review routing for low-confidence or high-impact changes.
10. Regression tests and rollback to the prior published version.

A high model confidence score alone is never sufficient evidence of correctness.

## Candidate-facing behaviour

Students should not classify PYQs, syllabus topics, current affairs or learning resources manually. They should only configure their target exams, attempt years, language, availability and preferences, and log their learning.

The system should explain why an update matters:

- “The official notification changed the application deadline; your selected attempt plan has been recalculated.”
- “A new official report adds evidence to this topic; your notes and revision brief were updated.”
- “This topic has weak coverage for your selected exam; a new study module and practice set are being prepared.”
- “This question is withheld because its answer is not sufficiently supported by the available sources.”

## Operational roadmap

### A. Reliability foundation
- Introduce a durable job table/queue with idempotency keys, leases, heartbeat, retry/backoff, dead-letter handling and per-task audit.
- Split long-running specialist tasks into bounded jobs; retain the existing worker as a migration path.
- Add per-provider rate limits, token/cost budgets and circuit breakers.
- Add metrics for queue age, retries, source failures, provider errors, generated content, validation failures and publication latency.

### B. Agent orchestration
- Implement a registry of versioned agent tasks and explicit input/output contracts.
- Add event triggers for source changes, syllabus gaps, new PYQs and content-quality regressions.
- Implement dependency-aware scheduling and prioritisation.
- Make agent runs resumable and safe under duplicate delivery.

### C. Academic quality and evaluation
- Create a human-labelled benchmark set for PYQ classification, syllabus crosswalks, factual claims and generated MCQs.
- Measure precision/recall and abstention rates; do not optimise only for the number of records classified.
- Evaluate retrieval relevance, citation support, answer defensibility and syllabus coverage by exam.
- Add sampled expert review and regression gates before broad publication.

### D. Product integration
- Add an Academic Intelligence dashboard showing agent health, last successful checks, source freshness, content coverage, proposed changes and failure reasons.
- Show students only validated, relevant outputs and clear update explanations.
- Provide admin review queues for exceptions; never turn those queues into candidate manual classification tasks.

## Deployment and safety constraints

- Use official and permitted sources; publisher hosting does not automatically grant redistribution rights.
- Keep source acquisition and AI inference separate from publication decisions.
- Preserve the free/local inference preference and fail gracefully when providers are unavailable.
- Use bounded workers and shared PostgreSQL/Redis infrastructure; do not run multiple uncoordinated schedulers against the same work.
- Alert on repeated official-source failures instead of treating a zero-change poll as proof that a source was checked successfully.
- Keep staging isolated from development and production data.
- Require backup, restore, load, worker-crash and provider-outage drills before production operation.

## Acceptance criteria for calling PrepCompass continuously agentic

The product should not be described as fully autonomous until it demonstrates, in a real staging database:

- Scheduled source checks and recorded outcomes over multiple cycles.
- Detection and versioning of a controlled official-source change.
- Automatic creation and successful recovery of durable work after worker interruption.
- End-to-end generation of a study update and test set from traceable source evidence.
- Quality gates that reject unsupported claims and ambiguous questions.
- Verified exam-date change propagation to affected candidate plans and alerts.
- Exam-wise coverage reports based on actual content, not catalogue links alone.
- Operational visibility into failures, retries, stale sources and agent run history.

Until these are demonstrated, the accurate description is: **PrepCompass has recurring acquisition and AI-generation workers, and is being extended toward a fully orchestrated agentic academic operations system.**
