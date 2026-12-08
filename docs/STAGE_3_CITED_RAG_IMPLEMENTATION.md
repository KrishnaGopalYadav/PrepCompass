# Stage 3 — Citation-backed study assistant (first release)

## Delivered scope

This milestone introduces an authenticated, local-first knowledge index and a citation-first study assistant. It is deliberately a dependable lexical-RAG baseline rather than a claim that vector search, live web research or an autonomous research agent already exists.

### Knowledge sources indexed

- Curated syllabus nodes, including their exam, stage, paper, cycle, issuing source and verification status.
- PYQ records only after human approval. Shared PYQ text is indexed only when its paper metadata is marked licensed or public domain; private uploaded records are visible only to their owner.
- Page text from user-owned uploads, scoped to the uploading account.
- Shared document-page text only for licensed/public-domain records.

Pending-review questions, rejected questions, link-only documents and permission-pending text are excluded. Source URLs and locators are retained in each citation.

### Retrieval and answer generation

- SQLite FTS5 provides full-text lexical retrieval; chunks retain a stable source key, content hash, exam/stage/paper/year, topic IDs, page/section locator and source URL.
- Chunks are split into bounded overlapping passages. Rebuilds replace only the requesting user's private index and preserve shared chunks, avoiding cross-account data loss.
- Search can be filtered by exam and stage. Topic metadata is retained for future topic-aware ranking.
- The study assistant supplies retrieved evidence to the existing free-only Gemini/Groq/Ollama provider adapter.
- Model output must conform to a strict JSON shape and cite one or more retrieved integer chunk IDs. Every cited ID is checked against the actual retrieval set. Invalid/missing citations reject the synthesis.
- If no provider is configured or generation fails validation, the API returns retrieved source extracts and an explicit retrieval-only notice instead of an unsupported generated answer.
- If retrieval returns no evidence, the API returns an insufficient-evidence state.
- Query hashes, retrieved chunk IDs, provider/model and result status are retained in a per-user audit table. Raw questions and API secrets are not stored in this audit record.

## API

- GET /api/knowledge/status — current user's index status and source counts.
- POST /api/knowledge/index — build/refresh shared and current-user index content.
- POST /api/knowledge/search — retrieve relevant cited source extracts.
- POST /api/knowledge/ask — retrieve evidence, attempt citation-validated synthesis, and return citations or a retrieval-only fallback.

All endpoints require the existing authenticated PrepCompass session.

## Frontend

- /study-assistant — exam/stage filters, question composer, index status, rebuild action, cited response and source excerpts.
- New item in the collapsible Insights navigation group.
- Works in the existing light and dark themes.

## Safeguards

- No arbitrary URL fetch, crawling or automatic external-document ingestion.
- No link-only or permission-pending document text is indexed as shared material.
- Private uploads and extracted text are account-scoped.
- Human approval is required before PYQs become retrieval material.
- Citation IDs are validated server-side; the model cannot invent a source record and have it accepted.
- Provider keys remain server-side. Only allowlisted free hosted models and local Ollama remain supported; paid fallback stays disabled.
- Retrieval is evidence discovery, not proof of completeness. A missing result is not proof that a topic or fact is absent from official sources.

## Current limitations / next increments

1. Retrieval is lexical (SQLite FTS5), not semantic vector retrieval. Add local embeddings and a local vector index only after retrieval evaluation demonstrates the need.
2. Ranking is a transparent lexical overlap baseline; no cross-encoder reranker is installed.
3. Source content is limited to indexed PrepCompass syllabus, approved PYQs and permitted PDFs. Live current-affairs research and daily/weekly magazine generation are separate next milestones.
4. OCR and heuristic extraction limitations remain inherited from Stage 2D. Review scanned or complex pages before approving questions.
5. Mains answer evaluation, study-plan-aware tutoring, memory of user learning preferences and automatic mastery updates are not part of this release.
6. No model-generated answer is a substitute for reading the cited source or checking the latest exam-cycle notification.

## Local verification

The CI backend workflow runs pytest and the frontend workflow builds Next.js. To run tests in the existing local Docker environment where pytest is not installed in the persistent API image:

```bash
docker compose run --rm --no-deps -v "$PWD/backend:/workspace" -w /workspace api sh -c "python -m pip install pytest==8.3.4 && python -m pytest -q"
```

After merge, rebuild the API and frontend with:

```bash
docker compose up --build -d
```


## Offline retrieval evaluation

The Phase 3 evaluation increment adds a provider-independent harness in
`backend/app/rag_evaluation.py`:

- Precision@K and Recall@K against a human-curated set of relevant chunk IDs.
- Mean reciprocal rank and hit rate.
- Exam/stage scope-leakage counts and rates.
- Shared strict validation of model-supplied citation IDs against the exact retrieved set.

The evaluator does not grade factual correctness, citation entailment, source authority,
or corpus completeness. Those require separate labelled answer-quality review.
Maintain balanced relevance labels for CSE, IFoS, UPPSC PCS and ACF/RFO across
Prelims, Mains and specialist subjects. Never use model-generated retrieval results
as the gold labels.

## Remaining evaluation work

1. Curate and adjudicate a balanced relevance benchmark.
2. Compare lexical-only, semantic-only and hybrid retrieval on the same fixed cases.
3. Review factual claims and citation support separately from ranking metrics.
4. Track index freshness and coverage by exam, stage, source and cycle.
5. Preserve OCR uncertainty and page locators in evaluation samples.
