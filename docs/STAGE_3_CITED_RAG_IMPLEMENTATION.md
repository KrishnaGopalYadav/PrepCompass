# Stage 3 — Citation-backed study assistant

## Delivered foundation

PrepCompass has an authenticated knowledge index and a citation-first study assistant. Retrieval combines a dependable lexical baseline with optional local semantic similarity. This is a functioning first release of the RAG workflow, not yet a claim of exhaustive source coverage or calibrated answer quality.

### Indexed sources and permissions

- Curated syllabus nodes with exam, stage, paper, cycle, issuing source and verification status.
- PYQs only after human approval. Shared question text is indexed only when the paper is marked licensed or public domain; private uploads remain owner-scoped.
- Page text from user-owned uploads, scoped to the uploading account.
- Shared document-page text only when reuse rights permit indexing.
- Approved current-affairs summaries and approved official exam notices, retaining source URLs and exam/topic mappings.
- Curated base-material learning paths and publisher resource links, clearly distinguished from the underlying publisher's full text.

Pending-review/rejected questions, permission-pending text and link-only document content are not treated as study evidence. Link-only references may be searchable as provenance metadata, with an explicit statement that no document text has been extracted.

## Retrieval

- SQLite uses FTS5 lexical search; PostgreSQL uses its native full-text search.
- Chunks retain source keys, content hashes, exam/stage/paper/year, topic IDs, page/section locators and source URLs.
- Bounded overlapping passages are used; rebuilding a user's index replaces only that user's private chunks and preserves shared content.
- Retrieval can be filtered by exam and stage, with optional topic metadata boosting.
- Optional semantic retrieval uses local Ollama embeddings. Embeddings are stored with chunk ownership and semantic search is blended with lexical results when available. If Ollama is unavailable, lexical retrieval continues.
- Semantic indexing is explicitly triggered and can be batched. It is not a paid hosted embedding dependency.

## Answer generation and citation safeguards

- The study assistant supplies retrieved evidence to the existing allowlisted free/local AI provider adapter.
- The model must return a structured answer and citation chunk IDs.
- Citation IDs are validated against the exact retrieved evidence set using a shared validator; non-integer, missing or invented IDs reject synthesis.
- If generation is unavailable or validation fails, the API returns cited source extracts with a retrieval-only explanation rather than an unsupported answer.
- If retrieval finds no evidence, the API returns an insufficient-evidence state.
- Query hashes, retrieved chunk IDs, provider/model and result status are stored in a per-user audit record; raw questions and API secrets are not stored in this audit record.

## API

- GET /api/knowledge/status
- POST /api/knowledge/index
- POST /api/knowledge/search
- POST /api/knowledge/ask
- POST /api/knowledge/semantic-index
- GET /api/knowledge/semantic-status

All endpoints require authentication and respect account-level access boundaries.

## Frontend

- /study-assistant provides exam/stage filters, question composer, index status, rebuild action, cited response and source excerpts.
- It is available from the Insights navigation and supports the existing light/dark themes.

## Safeguards

- No arbitrary URL fetching is performed by a user query.
- Link-only and permission-pending text is not indexed as shared study evidence.
- Private uploads and extracted text are account-scoped.
- Human approval remains required before PYQs become retrieval material.
- Provider keys remain server-side; paid fallback remains disabled.
- Retrieval is evidence discovery, not proof of completeness. Absence from results does not prove a fact is false or absent from all official sources.

## Phase 3 evaluation increment (in progress)

The next increment adds an offline, provider-independent retrieval benchmark harness:
- Precision@K and Recall@K.
- Mean reciprocal rank and hit rate.
- Exam/stage scope-leakage reporting.
- Strict citation-ID validation reusable by both tests and the live answer endpoint.

The harness requires a human-curated set of relevant chunk IDs. It does not grade factual correctness, source authority, completeness or hallucination rate; those require separate labelled answer-quality evaluations. Evaluation reports must be retained across retrieval changes so semantic models and ranking changes can be compared rather than assumed to improve quality.

## Remaining work

1. Build and maintain a balanced, human-labelled retrieval set for CSE, IFoS, UPPSC PCS and ACF/RFO, covering Prelims, Mains and specialist subjects.
2. Run the benchmark against lexical-only, semantic-only and hybrid retrieval; tune fusion and topic boosts based on measured results.
3. Add factual answer-quality review with claim-level citation support, contradiction and unsupported-claim checks.
4. Add retrieval freshness and index coverage dashboards by exam/source/cycle.
5. Evaluate answer quality on scanned, tabular and multi-page source material; retain OCR uncertainty in citations.
6. Consider a dedicated vector index only after corpus scale and benchmark results justify it.
7. Add study-plan-aware tutoring and richer Mains answer-writing workflows without presenting formative feedback as official marks.

## Verification

Backend CI runs pytest; frontend CI builds Next.js; PostgreSQL integration has its own workflow. A passing test suite validates automated cases only. Run the local Docker smoke-test and verify actual source counts, permissions and citations before treating the product as accepted.
