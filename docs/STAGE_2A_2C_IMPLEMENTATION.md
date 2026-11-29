# Stage 2A–2C — Acquisition, PYQ review and assessment workflow

## Scope implemented in this increment
- Source-check history and bounded, explicit source-page checks (no background crawling).
- Paper/document metadata records linked to an existing curated source.
- Question staging, answer-key provenance fields, topic tags and explicit human approval/rejection.
- Personal mock tests built only from reviewed questions; attempt, response and submission records.
- Coverage report for papers by exam/stage/year/status and questions by review state.

## Safety and rights
The initial workflow records source URLs and metadata; it does not mirror remote PDFs or scrape arbitrary sites. Source checks are explicit user-triggered HTTPS requests to the registered source's exact canonical/landing host, with redirects disabled and a small response cap. A discovered link is not proof of permission to reproduce a document. Keep third-party/NCERT/coaching content link-only unless rights permit storage. Do not add generated questions to official PYQ records.

## Review gates
New papers start as discovered; new questions start as pending review. Only approved questions can enter a mock test. Official answer keys must be tied to an official source and their status (provisional, official, corrected) must be preserved. Question records carry document, cycle, paper and source provenance.

## Known limitations / next work
- This increment does not implement a full HTML crawler, PDF download/OCR, automatic question extraction, embeddings or RAG.
- UPPSC pages can be dynamic and link expiry is handled by manual re-discovery; no guessed attachment URLs.
- Current mock scoring is limited to MCQ questions with a recorded answer object; manual review is required before approving questions/keys.
- Add OCR confidence, per-option answer explanations, topic-level analytics, generated-practice isolation, timed client UI and scheduled source freshness jobs in subsequent increments.
- The coverage report is record coverage, not proof of archive completeness.
