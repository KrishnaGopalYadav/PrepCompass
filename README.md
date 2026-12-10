# PrepCompass

**Plan. Prepare. Progress.**

PrepCompass is a local-first, AI-assisted examination preparation platform being engineered toward a global, multi-tenant system supporting thousands of examinations and a long-term ambition of billions of registered users.

## Canonical architecture

The `docs/` directory intentionally contains only these two authoritative architecture documents:

- [Global High-Level Design (HLD)](docs/HIGH_LEVEL_DESIGN.md) — product vision, global scale envelope, regional/cell topology, examination model, data architecture, technology choices and rationale.
- [Global Low-Level Design (LLD)](docs/LOW_LEVEL_DESIGN.md) — module boundaries, tenant routing, database and event contracts, durable agent workflows, security, testing and the repository-evidence gap assessment.
- [Phase 1–2 Release Audit](docs/PHASE_1_2_RELEASE_AUDIT.md) — current evidence, CI results, candidate/content acceptance gates and staging release blockers.
- [Railway Staging Deployment Runbook](docs/STAGING_DEPLOYMENT_RAILWAY.md) — staging topology, build configuration, environment variables, population, acceptance and rollback.

The HLD and LLD define the target architecture. The LLD's implementation assessment distinguishes repository code from CI, environment, operational and release evidence. A target design is not a claim of current production capacity.

## Current technology foundation

- Backend: Python 3.12, FastAPI and Pydantic
- Web: Next.js, React and TypeScript
- Database: PostgreSQL 16 (primary); SQLite compatibility for selected local/test paths
- Cache: Redis 7
- AI inference adapters: Gemini, Groq and Ollama
- Local runtime: Docker Compose
- Cross-platform foundations: Capacitor mobile shell and Tauri desktop shell

## Run locally

Prerequisite: Docker Desktop.

```bash
git clone https://github.com/KrishnaGopalYadav/PrepCompass.git
cd PrepCompass
docker compose up --build
```

Local endpoints:
- Web application: http://localhost:3011
- API health: http://localhost:8011/api/health
- API documentation: http://localhost:8011/docs

To stop: `docker compose down`. Persistent data remains in the configured data directory and Docker volumes.

## Engineering status

The repository currently provides a single-repository application foundation with candidate, examination, academic-content, AI-provider, RAG, assessment, learning and notification modules. The global architecture described in the HLD is a target. Regional cells, global tenant placement, distributed event streaming, durable multi-agent orchestration, sharded data planes and billion-user capacity have not been certified.

See the **Implementation Gap Assessment** in the LLD and the Phase 1–2 Release Audit for the audited repository baseline, evidence limitations and prioritised next steps.

## Development checks

Backend tests:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q
```

Frontend checks:

```bash
cd frontend
npm install
npm run build
```

Do not commit real user data, database files, API keys or provider secrets. Use environment files for local credentials and a secrets manager for hosted deployments.
