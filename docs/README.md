# PrepCompass documentation index

## Canonical architecture documents

These are the single source of truth for current product design and implementation status.

1. [High-Level Design](HIGH_LEVEL_DESIGN.md) — product vision, context and architecture diagrams, components, flows, database and technology choices, rationale, security, scalability and release principles.
2. [Low-Level Design](LOW_LEVEL_DESIGN.md) — module boundaries, API contracts, logical schema, agent contracts, durable job lifecycle, RAG, quality, security and tests.
3. [Implementation Gap Analysis](IMPLEMENTATION_GAP_ANALYSIS.md) — repository snapshot, evidence-backed maturity, architectural gaps and prioritised implementation plan.

## How to interpret documentation

- **HLD** answers what the product is, how major components interact and why the architecture was selected.
- **LLD** answers how each component is expected to behave and integrate.
- **Gap Analysis** answers what is actually present in the repository and what remains unimplemented or unverified.
- **Runbooks** explain how to execute operational procedures.
- **Phase and stage reports** preserve historical decisions, acceptance evidence and implementation context. They are not a substitute for the current HLD/LLD.
- **Subsystem designs** may contain deeper domain detail, but must not contradict the canonical architecture.

## Retained operational and subsystem references

- [Agentic Academic Operations](AGENTIC_ACADEMIC_OPERATIONS.md)
- [Release Database Population Runbook](RELEASE_DATABASE_POPULATION_RUNBOOK.md)
- [Release Operations Runbook](RELEASE_OPERATIONS_RUNBOOK.md)
- [Environment Separation](ENVIRONMENT_SEPARATION.md)
- [Data and Performance Architecture](DATA_AND_PERFORMANCE_ARCHITECTURE.md)
- [Rights-aware Source Ingestion](RIGHTS_AWARE_SOURCE_INGESTION.md)
- [AI Knowledge, RAG and Content Engine](AI_KNOWLEDGE_RAG_AND_CONTENT_ENGINE.md)
- [Personalised Exam Planner Design](PERSONALISED_EXAM_PLANNER_DESIGN.md)
- [Cross-platform Launch and Releases](CROSS_PLATFORM_LAUNCH_AND_RELEASES.md)

Historical design documents are retained to preserve audit history. Architecture authority notices at the top of superseded documents direct readers to the canonical HLD/LLD.
