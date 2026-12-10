# PrepCompass

**Plan. Prepare. Progress.**

PrepCompass is a local-first study management application for integrated preparation for UPSC Civil Services, Indian Forest Service, UPPSC PCS and UPPSC ACF/RFO.

## Canonical architecture and design authority

The current product architecture is defined by these three documents. They supersede overlapping older architecture/roadmap descriptions; subsystem runbooks and historical phase evidence remain useful for implementation detail and audit history.

- [High-Level Design (HLD)](docs/HIGH_LEVEL_DESIGN.md) — complete product vision, component architecture, end-to-end flows, data strategy, technology choices and rationale.
- [Low-Level Design (LLD)](docs/LOW_LEVEL_DESIGN.md) — module boundaries, API contracts, logical database schema, agent execution, queue lifecycle, security and testing.
- [Implementation Gap Analysis](docs/IMPLEMENTATION_GAP_ANALYSIS.md) — repository evidence, current maturity, missing capabilities and prioritised delivery plan.

Use the HLD for product and architecture decisions, the LLD for implementation contracts, and the gap analysis for current-state claims. A target design is not evidence that a component is already operational.

## Product principles
- Local-first and self-hostable: Docker Compose uses PostgreSQL by default; the SQLite compatibility path remains available for lightweight tests and development.
- Practical planning: daily targets, syllabus progress, study sessions, revision and tests.
- Multi-exam aware: shared General Studies foundation with exam-specific requirements.
- AI-assisted, not AI-dependent: exportable progress snapshots can be shared with ChatGPT for analysis and plan adjustments.


## Stage 2D / 2E — PYQ ingestion and timed assessments

The document pipeline supports permitted PDF upload, page-wise text extraction/OCR, source-page provenance, answer-key versioning and authenticated previews. Official paper links are discovered in the background; paper metadata is inferred from explicit source evidence, with a free/local-AI fallback for ambiguous labels. Extracted questions are automatically topic-classified by free/local AI, with a deterministic taxonomy fallback when no free provider is available. Candidates do not manually tag questions. The review workspace is for extraction quality, paper identity, answer-key and rights exceptions—not routine topic classification.

- PYQ document library: `/resources`
- Quality/exception review queue: `/pyq-review`
- Mock assessment builder: `/assessments`
- Timed assessment runner and results: `/assessments/{id}`

See [Stage 2D and 2E implementation notes](docs/STAGE_2D_2E_IMPLEMENTATION.md) for safeguards and limitations. Only records meeting source, rights, identity and extraction-quality gates enter assessments. The assessment builder is a configurable practice tool, not an assertion that it reproduces every current official exam blueprint.

## Technology
- Frontend: Next.js, React and TypeScript
- Backend: FastAPI (Python)
- Database: PostgreSQL (Docker default), with SQLite compatibility for tests and development
- Local runtime: Docker Compose

## Current milestone: Planner C — source-linked syllabus and optional-subject catalogue
- Versioned syllabus sources for CSE 2026, IFoS 2026 and UPPSC PCS / ACF-RFO 2025
- Stage and paper outline nodes with source locators and source URLs
- Explicit crosswalks for IFoS/CSE preliminary screening and UPPSC common prelims
- Account-scoped optional-subject selection: one for CSE, two for IFoS and ACF/RFO
- Server-side validation of prohibited IFoS / ACF-RFO optional combinations
- Syllabus browser at `/syllabus`; historical sources are explicitly marked incomplete and not a substitute for 2028 notices

## Previous milestone: Planner B — rolling daily plan generation and task progress
- Generate a deterministic, rolling 28-day schedule from the saved preparation profile
- Respect selected study weekdays and reserve a 15% daily capacity buffer
- Create focused learning, active-recall and practice blocks
- Persist versioned plans and account-scoped daily tasks in SQLite
- View tasks by date and mark work completed with actual minutes
- Clearly label starter topics as provisional until official syllabus sources are verified

## Previous milestone: Planner Foundation — multi-exam setup and candidate profile
- Account-scoped exam catalogue for UPSC CSE, IFoS, UPPSC PCS and ACF/RFO
- Select multiple exams with independent attempt years
- Save preparation start date, study medium, weekly study days, daily hours and current level
- Responsive guided planner setup with exam cards, progress steps and review screen
- Planner catalog, setup, save and overview APIs

## Previous milestone: Phase 2A — accounts and private workspaces
- Email/password registration and sign-in
- Optional Google OAuth 2.0 sign-in with state validation and PKCE
- HTTP-only, hashed server-side sessions
- Authenticated dashboard and study-session APIs
- Per-account study-session isolation
- SQLite migration that leaves pre-account legacy records unassigned
- Regression tests for authentication, isolation and migration

## Previous milestone: Phase 1 foundation
- Responsive dashboard shell
- Daily study goal and tracked study time
- Record a study session with subject, topic, duration and notes
- Recent study-session history
- FastAPI health and dashboard endpoints
- SQLite persistence through a Docker volume

## Run locally with Docker

Prerequisites: Docker Desktop installed and running.

```bash
git clone https://github.com/KrishnaGopalYadav/PrepCompass.git
cd PrepCompass
docker compose up --build
```

Open:
- Frontend: http://localhost:3011\n- Syllabus browser: http://localhost:3011/syllabus
- API health: http://localhost:8011/api/health
- API documentation: http://localhost:8011/docs

To stop: `docker compose down`. Your data remains in `backend/data`.
To stop and remove containers only: `docker compose down`. Do not delete `backend/data` if you want to retain your records.

## Run without Docker

Backend:
```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Frontend (in a second terminal):
```bash
cd frontend
npm install
npm run dev
```

Set `NEXT_PUBLIC_API_BASE_URL=http://localhost:8011` if needed.


## Account setup

On first launch, open the frontend and create an account. Each account has a separate study history. Email/password accounts require a password of at least 10 characters.

### Optional Google sign-in

1. Open Google Cloud Console and create/select a project.
2. Configure the OAuth consent screen for the intended audience.
3. Create an OAuth Client ID with application type **Web application**.
4. Add this authorised redirect URI exactly:
   `http://localhost:8011/api/auth/google/callback`
5. Copy `backend/.env.example` to `backend/.env`.
6. Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `backend/.env`.
7. Restart/rebuild the services: `docker compose up --build -d`.

Google credentials belong to the application operator, not each end user. Never commit `backend/.env`, publish the client secret, or paste it into chat. Email/password registration works even when Google credentials are not configured.

For local HTTP development, `COOKIE_SECURE=false` is expected. For an HTTPS deployment, set `COOKIE_SECURE=true`, use HTTPS redirect/origin URLs, and store secrets in the deployment's secret manager.

### Existing study data

The database migration adds a nullable `user_id` to existing study sessions. Old rows remain unassigned and are not automatically exposed to the first account that registers. This is intentional to prevent accidental disclosure in a multi-user installation. A deliberate legacy-data import/claim workflow can be added after the owner verifies which account should receive those records.

### Backend tests

From the repository root:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q
```

## Preparation profile defaults
The initial product plan is based on the following preparation context and can be edited in later milestones:
- Target year: 2028
- Exams: UPSC CSE, UPSC IFoS, UPPSC PCS, UPPSC ACF/RFO
- Medium: English
- Available study time: approximately 2–3 hours/day
- Provisional optionals: Sociology (CSE); Forestry and Geology (IFoS / ACF-RFO, subject to the relevant notification)

Exam rules and eligibility must always be checked against the notification for the relevant examination year. UPPSC PCS does not have an optional subject; ACF/RFO and IFoS have their own subject requirements.

## Product roadmap

1. Foundation and study-session tracking
2. Multi-user accounts and secure authentication
3. **Personalised exam planner:** exam selection, attempt-year targets, candidate availability and rolling daily schedules (starter topics currently provisional); source-linked syllabus outline baseline added; next: complete 2028-verified topic trees and resource catalogue
4. Daily execution: calendar, task logging, timers, revision scheduling and resource library
5. Progress validation: planned-versus-actual analytics, topic mastery, tests/mocks and adaptive replanning
6. Progress export/import, ChatGPT study-coach workflow, backup and restore
7. Cross-platform packaging: installable web app (PWA), Android app, iPhone/iPad app and macOS app, with a common product experience

See [Verified Syllabus Catalogue — Sources and API](docs/VERIFIED_SYLLABUS_CATALOG.md) for source cycles, optional-subject rules, APIs and limitations.\n\nSee [Personalised Exam Planner — Product and Technical Design](docs/PERSONALISED_EXAM_PLANNER_DESIGN.md) for the detailed user journey, data model, planning engine, acceptance criteria and delivery milestones.

## First-party study material base

PrepCompass includes an independently authored, exam-mapped study-material library. It is not a mirror of any coaching provider. The seed library is being expanded across core GS, CSAT, Uttar Pradesh state studies, forestry, geology and history/culture. Materials are mapped to the canonical topic taxonomy and indexed as a distinct first-party RAG source type. See [Original Study Material Base](docs/ORIGINAL_STUDY_MATERIAL_BASE.md).

## Agentic academic operations

PrepCompass already runs recurring source acquisition, syllabus and exam monitoring, PYQ classification, RAG refresh, topic-note generation, practice-question generation and exam-specific current-affairs editions. The target architecture, current limitations, publication gates and staging acceptance criteria are documented in [Agentic Academic Operations](docs/AGENTIC_ACADEMIC_OPERATIONS.md). The current scheduler is a meaningful foundation, not yet a fully orchestrated autonomous agent platform.

## Repository audit and content foundation

- [Stage 1 — Repository Audit and Verified Baseline](docs/STAGE_1_REPOSITORY_AUDIT.md)
- [Stage 2 — Content and Data Foundation](docs/STAGE_2_CONTENT_DATA_FOUNDATION.md)
- [Starter GS / exam topic taxonomy](data/catalogs/gs_topic_taxonomy.json)
- [Topic-to-source learning map](data/catalogs/resource_learning_map.json)
- Authenticated resource registry: `GET /api/resources/sources`
- Authenticated PYQ discovery catalogue: `GET /api/resources/pyqs`

The Stage 2 catalogue registers official exam authorities, government publications, datasets, forestry resources, NCERT catalogues and clearly-labelled secondary analysis. It contains discovery metadata and source links, not a claim that all linked papers or documents have been downloaded, parsed or verified.

## AI knowledge, RAG and agentic preparation engine

PrepCompass is designed around specialised, evidence-grounded agents coordinated by a controlled supervisor/orchestrator. The canonical HLD and LLD define the target agentic platform. The gap analysis distinguishes the existing sequential recurring worker and specialist workflows from the durable orchestrator and control plane still to be implemented.

- [High-Level Design](docs/HIGH_LEVEL_DESIGN.md) — canonical product architecture, agents, data platform, technology decisions and rationale.
- [Low-Level Design](docs/LOW_LEVEL_DESIGN.md) — implementation contracts, logical schema, task lifecycle, security and test design.
- [Implementation Gap Analysis](docs/IMPLEMENTATION_GAP_ANALYSIS.md) — evidence-based current state and remaining work.
- [Agentic AI Product and Architecture Design — historical](docs/AGENTIC_AI_PRODUCT_AND_ARCHITECTURE_DESIGN_2026-12-08.md) — retained for the original detailed role catalogue and historical design decisions.
- [AI Knowledge, RAG, Adaptive Learning and GS Content Engine](docs/AI_KNOWLEDGE_RAG_AND_CONTENT_ENGINE.md) — source governance, knowledge pipeline, RAG, learning loop, current-affairs publishing and phased delivery.
- [Personalised Exam Planner — Product and Technical Design](docs/PERSONALISED_EXAM_PLANNER_DESIGN.md) — candidate journey, plan model, deterministic scheduling and approval boundary.

Docker Compose provisions PostgreSQL 16 and configures API/worker with DATABASE_URL. SQLite compatibility remains via DATABASE_PATH for legacy/lightweight/test paths; module-by-module PostgreSQL parity must be verified rather than inferred from configuration alone. SQLite FTS5 lexical search is not PostgreSQL-native. See the dated architecture document for the explicit database boundary and migration requirements.

## Privacy
Do not commit real study records, database files, API keys or personal secrets. Local database files are ignored by Git.


## Stage 3 — citation-backed study assistant

PrepCompass now has a first-release knowledge index and study assistant foundation: curated syllabus nodes, human-approved PYQs (with rights-aware indexing), and permitted PDF text are indexed with source/page provenance. The authenticated /study-assistant workspace supports exam/stage-scoped retrieval and answers that must cite retrieved source chunk IDs. If free AI inference is unavailable or citations fail validation, it shows source extracts instead of an unsupported generated answer.

See docs/STAGE_3_CITED_RAG_IMPLEMENTATION.md for the API, data safeguards and current limitations. The current retrieval path uses PostgreSQL full-text search or SQLite FTS5 according to the database backend, with optional local Ollama embeddings stored in the semantic index. Retrieval quality and production-scale semantic search remain subject to evaluation.


## Cross-platform launch and releases

PrepCompass is being prepared for a single connected product across the website, Android, iPhone, iPad, macOS and Windows. The website remains the shared application; Capacitor provides Android/iOS/iPadOS shells and Tauri provides macOS/Windows shells. All clients use the same FastAPI service and PostgreSQL account data.

- PWA manifest and service-worker update prompt are available in the web client.
- `GET /api/platform/release` exposes app version, minimum supported version and release channel.
- Version-tagged GitHub releases publish immutable web/API container images to GHCR.
- Android and iOS/iPadOS native binaries are store-managed (Google Play and App Store/TestFlight).
- macOS and Windows packages use signed Tauri updater artifacts.

See [Cross-platform launch and update architecture](docs/CROSS_PLATFORM_LAUNCH_AND_RELEASES.md) and [Release operations runbook](docs/RELEASE_OPERATIONS_RUNBOOK.md). Native store credentials, signing identities, production hosting and a public domain are deployment prerequisites and are not included in source control.


## Five-year preparation and autonomous exam intelligence
PrepCompass supports attempt years up to five years ahead, annual/quarterly roadmaps, scheduled UPSC/UPPSC source monitoring, review-gated official date extraction, exam-specific current-affairs editions, and a user-scoped grounded knowledge index. See [Five-year roadmap and automation](docs/FIVE_YEAR_ROADMAP_AND_AUTOMATION.md).

## Notifications and preparation progress
The app includes a persistent in-app notification inbox, per-account preferences, approved official-exam alerts, deadline reminders, daily goal achievements, daily/weekly/monthly study progress reports, and an optional SMTP email delivery queue. SMS and WhatsApp use verified phone consent with withdrawal controls and optional provider integrations; browser push supports per-browser subscriptions and VAPID delivery; native push still requires FCM/APNs integration; see [Notifications and progress alerts](docs/NOTIFICATIONS_AND_PROGRESS_ALERTS.md).

## Scalability and performance architecture

See [Scalability and Performance Architecture](docs/SCALABILITY_PERFORMANCE_BLUEPRINT.md) for the target application, data, caching, RAG, ingestion, capacity, security, reliability and scale-out design, with a clear separation between implemented foundations and work not yet certified.
