# Stage 2D and 2E — PYQ acquisition, review and mock assessments

## Scope

This milestone extends the Stage 2A–2C source registry, paper metadata, question review and mock workflow. It does not replace the existing schema or treat catalogue discovery as proof of archive completeness.

### Stage 2D: document pipeline

- Register paper metadata against an enabled curated source and a registered HTTPS host.
- Upload only user-provided, public-domain or licensed PDFs. Link-only and permission-pending records cannot accept file uploads.
- Enforce a 15 MB upload cap, PDF signature validation, 500-page processing cap, generated storage names and SHA-256 document identity.
- Store uploaded files outside the web root under the persistent application data volume.
- Extract page text and store page-level hashes, extraction method, character counts and page numbers.
- Use Tesseract OCR on pages without selectable text when the optional OCR engine is installed. If unavailable, report `needs_ocr` rather than pretending the scan was read.
- Use conservative numbered-block parsing to create candidate question records with page locators and extraction confidence.
- Run automatic exam-, stage- and paper-aware topic classification in the background. Configured free/local AI is used where available; a transparent syllabus-keyword fallback runs when AI is unavailable or uncertain. Low-confidence records remain explicitly unmapped rather than receiving invented tags.
- Keep OCR quality, paper identity, question completeness, answer-key verification and rights as separate validation dimensions. Internal quality review remains a publication gate for scored assessments; candidates are not asked to classify or tag questions.
- Provide an internal review queue with question/option correction, page provenance, source PDF preview and mark-scheme verification.
- Version provisional, official and corrected answer keys. Answer-key URLs must use the curated source's registered HTTPS host.
- Keep uploaded document metadata, extracted text, question records and answer keys private to the uploading account. Curated metadata records without uploaded files remain shared.

### Stage 2E: assessment workflow

- Build configurable PYQ-only assessments by exam, stage, optional paper code, question count and duration.
- Include only human-approved question records from shared documents or the current user's private uploads.
- Snapshot answer-key status, answer and mark scheme when a test is created. Later answer-key corrections do not silently change an existing test's scoring.
- Create account-scoped attempts with server-side deadlines.
- Save MCQ selections as users answer; written responses can be saved on blur.
- Provide question navigation, mark-for-review flags, remaining-time display and submission.
- Score only MCQs with official or corrected answer keys; provisional or missing keys are reported as unscored/unanswered.
- Show per-question result review and attempt history.

## User interface

- `/resources`: register paper metadata, upload permitted PDFs, inspect inventory and add answer-key versions.
- `/pyq-review`: inspect and edit pending extraction candidates, view the source PDF/page text, apply topic suggestions and approve/reject.
- `/assessments`: create and list timed PYQ practice tests.
- `/assessments/[id]`: start/resume a timed attempt, navigate questions and review submitted results.

## API additions

- `POST /api/resources/documents/{id}/upload`
- `GET /api/resources/documents/{id}/file`
- `GET /api/resources/documents/{id}/pages`
- `POST /api/resources/documents/{id}/answer-keys`
- `GET /api/resources/documents/{id}/answer-keys`
- `PATCH /api/resources/questions/{id}`
- `POST /api/resources/questions/suggest-topics`
- `GET /api/resources/topics`
- `GET /api/assessments/{id}`
- `GET /api/assessments/attempts/{id}/result`

Existing Stage 2A–2C routes remain in place.

## Data and rights safeguards

- A scheduled worker discovers official PDF candidates from allowlisted publisher pages and sitemaps. Discovery does not imply download permission.
- Source checks remain restricted to registered hosts, their exact apex or www alias, robots policy and bounded crawl limits.
- PDF bytes are downloaded only when the document-specific reuse policy explicitly permits it; link-only and permission-pending records remain references.
- The uploader must select a storage-rights status before attaching a PDF. A user-provided file is private to that account and is not shared with other users.
- File names supplied by the browser are not used for storage paths.
- PDF uploads are not served unless the authenticated account owns the uploaded file (or the document is a shared metadata record).
- Extracted text and question candidates are not official verification. Human review is mandatory before mock use.
- Topic classification is automatic and provenance-bearing. AI and deterministic fallback classifications are recorded separately with confidence and rationale; neither is treated as proof of OCR quality, official paper identity or answer-key correctness.
- OCR is optional at runtime; Docker installs the English Tesseract engine. Non-Docker environments without Tesseract continue to support text PDFs and report scanned pages that need OCR.
- A source link and metadata do not establish copyright permission. Store or redistribute documents only when the relevant rights allow it.

## Deliberate limitations

- The parser is a first-pass heuristic, not a general-purpose OCR/layout understanding system. Multi-column papers, diagrams, maps, tables, mathematical notation, assertion-reason layouts and questions spanning pages may need manual correction.
- Automated discovery now scans registered official source pages, but dynamic archives, portal filters, expiring attachments and inaccessible records mean it cannot claim full UPSC/UPPSC archive completeness. Documents that are not licensed for ingestion remain link-only. User uploads are supported only for files the uploader is entitled to process.
- Official exam patterns and marking schemes can change. The builder is a configurable PYQ practice blueprint and does not claim to reproduce the latest official test scheme automatically.
- The current test builder selects approved questions by exam, stage and optional paper code. More advanced blueprint weighting, section timing, CSAT-specific question modes and full descriptive answer evaluation can be layered on after source/question coverage is dependable.
- Written answers are collected but not automatically scored.
- OCR language packs beyond English are not bundled.
- Coverage metrics describe PrepCompass records only, not total official archive completeness.

## Verification

Backend tests cover PDF validation, page provenance, rights restrictions, question candidate extraction, taxonomy validation, answer-key versioning, private document isolation, mock attempt scoring snapshots and server-side deadlines. Frontend CI builds the Next.js application.

For local verification, install test dependencies in a disposable Compose run:

```bash
docker compose run --rm --no-deps -v "$PWD/backend:/workspace" -w /workspace api sh -c "python -m pip install pytest==8.3.4 && python -m pytest -q"
```

Rebuild the local application after merging:

```bash
docker compose up --build -d
```

The uploaded document directory is `/app/data/documents`, persisted through the existing `./backend/data:/app/data` Compose volume.
