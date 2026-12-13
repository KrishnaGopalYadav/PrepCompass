# PrepCompass staging deployment runbook — Railway

**Date:** 13 December 2026  
**Target:** isolated staging only  
**Recommended first region:** Singapore, subject to actual account availability and latency checks  
**Status:** deployment plan prepared; no Railway resources have been provisioned.

## 1. Staging topology

Use a small single-region staging deployment. Keep PostgreSQL and Redis private.

| Component | Deployment | Notes |
|---|---|---|
| Web | Railway service with root directory `/frontend`; uses `frontend/Dockerfile` | Build-time `NEXT_PUBLIC_API_BASE_URL` must point to the public HTTPS API domain |
| Backend runtime | Railway service with root directory `/`; uses the repository-root `Dockerfile` | Runs `app.staging_supervisor`; binds the API and two background processes in one container |
| PostgreSQL | Railway managed PostgreSQL | Private DATABASE_URL reference only |
| Redis | Private Redis service | Cache only; PostgreSQL remains authoritative |

### Why the backend is combined in staging

Document/PDF paths currently use the local filesystem under /app/data/documents. The API and workers must see the same files. A Railway volume is attached to one service; the current code does not yet have an S3-compatible object-storage adapter.

For staging only, app.staging_supervisor runs:
1. FastAPI API;
2. one durable scheduler process (AGENT_WORKER_MODE=scheduler);
3. one durable worker process (AGENT_WORKER_MODE=worker).

Attach one persistent volume at /app/data to this combined backend service. All three processes then share the same filesystem. This is a bounded staging workaround, not the production scale-out topology. Do not horizontally scale this combined service. Before separating API and workers or adding multiple backend replicas, implement and test shared object storage and migrate document storage paths.

## 2. Exact Railway service build configuration

The repository now has a dedicated root-level `Dockerfile` for Railway staging. It builds from the repository root and starts the staging supervisor. The existing `backend/Dockerfile` remains the API-only image used by local Docker Compose; do not replace it with the staging supervisor because Compose runs the API, scheduler and worker as separate services.

### Backend service (`friendly-alignment` or your chosen service name)

- Source: `KrishnaGopalYadav/PrepCompass`, branch `main` (or a staging branch you intentionally choose).
- Root Directory: `/` (not `/backend`).
- Builder: Dockerfile.
- Dockerfile: automatically detected at repository root as `/Dockerfile`; no `RAILWAY_DOCKERFILE_PATH` variable is required.
- Custom Start Command: `python -m app.staging_supervisor` (matches the root Dockerfile CMD).
- Healthcheck Path: `/api/health`.
- Target port: `8000`; the supervisor binds to Railway's `PORT` value and defaults to 8000.
- Attach the persistent volume to this service at `/app/data`.
- Keep replicas at exactly `1`; do not enable multi-region deployment or horizontal scaling for this combined filesystem-based staging runtime.

The root directory must remain `/`: the Dockerfile copies `backend/...` and `data/catalogs/...`. Railway's Root Directory filters the files downloaded for a deployment, so `/backend` makes those repository-root paths unavailable.

### Frontend service

- Source: the same repository and intended branch.
- Root Directory: `/frontend`.
- Builder: Dockerfile; Railway detects `/frontend/Dockerfile`.
- Target port: `3000`.
- Set `NEXT_PUBLIC_API_BASE_URL=https://<staging-api-domain>` as a service variable before the frontend build. The frontend Dockerfile declares this as a build argument and embeds it into the browser bundle.

Generate the API and web HTTPS domains after the services are configured. Then set the backend `FRONTEND_URL`, `BACKEND_URL` and exact `ALLOWED_ORIGINS` values, and redeploy both services. Never use a Railway private DNS URL as the browser-facing API base URL.

Do not set the backend build root to `/backend`: the root-level staging Dockerfile needs both `backend/` and `data/` from the repository.

## 3. Required environment variables

### Backend runtime

Set through the hosting provider's secret/variable interface, never commit real values:

- PREPCOMPASS_ENVIRONMENT=staging
- PREPCOMPASS_ALLOW_SYNTHETIC_DATA=false
- DATABASE_URL=<private Railway PostgreSQL reference>
- REDIS_URL=<private Redis URL>
- PORT=8000
- PREPCOMPASS_DATA_ROOT=/app/data
- PREPCOMPASS_DOCUMENTS_PATH=/app/data/documents
- COOKIE_SECURE=true
- FRONTEND_URL=https://<staging-web-domain>
- BACKEND_URL=https://<staging-api-domain>
- ALLOWED_ORIGINS=https://<staging-web-domain>
- APP_VERSION and MINIMUM_SUPPORTED_APP_VERSION set to the release candidate version
- RELEASE_CHANNEL=staging
- AGENT_CONTROL_PLANE_TOKEN=<unique random secret, at least 32 bytes>
- DB_POOL_MIN_SIZE=0
- DB_POOL_MAX_SIZE=3 (three backend processes share the database; budget connections across all three)
- DB_POOL_TIMEOUT=10

AI inference is optional for initial boot. If enabled, configure only approved free-inference providers, for example GEMINI_API_KEY and/or GROQ_API_KEY. Do not configure paid fallbacks. Ollama is not available merely because the local development configuration references host.docker.internal.

Keep SMTP, SMS and WhatsApp disabled until dedicated staging sender/provider credentials and explicit test-account consent are configured. Keep the rights-aware PDF reuse policy empty unless the exact source and reuse basis have been verified.

### Frontend build

Set `NEXT_PUBLIC_API_BASE_URL=https://<staging-api-domain>` as a Railway frontend service variable before building. The frontend Dockerfile declares a matching `ARG` and embeds it in the browser bundle; setting it only at runtime is too late. Use the public HTTPS API domain in the browser, not the private `*.railway.internal` hostname.

## 4. Database initialization and population

1. Provision the isolated staging PostgreSQL database and Redis service.
2. Deploy the backend once so application schema initialization runs.
3. Confirm API health at /api/health.
4. Run the idempotent release population command from the backend service:

```bash
python scripts/populate_release_database.py \
  --target-year 2028 \
  --source-batch 10 \
  --classify-limit 50 \
  --output /app/data/reports/release-database-population.json
```

5. Run the observational Phase 1–2 evidence audit:

```bash
python scripts/phase12_evidence_audit.py \
  --target-year 2028 \
  --output /app/data/reports/phase12-evidence-report.json
```

6. Inspect all four exam sections. Review missing syllabus topics, source failures, current-affairs date gaps, PYQ paper coverage, classification rates, answer-key status, RAG evidence and agent schedule/task state. A zero exit code is not a release PASS.
7. Do not fabricate PYQs, approve unverified answer keys, or copy proprietary coaching content to fill gaps.

Use a conservative first acquisition batch. Increase batch sizes only after source success, provider quotas and database load have been observed.

## 5. Staging acceptance checklist

### Platform
- [ ] Web and API use HTTPS.
- [ ] PostgreSQL and Redis are private; no public database endpoint.
- [ ] Persistent /app/data volume is mounted and survives a redeploy.
- [ ] API, scheduler and agent worker processes remain alive; unexpected child exit restarts the container.
- [ ] Logs expose process starts/exits and application errors without secrets.
- [ ] Agent control-plane operations are protected by AGENT_CONTROL_PLANE_TOKEN.

### Candidate experience
- [ ] Fresh registration, sign-in, sign-out and session persistence.
- [ ] Select multiple exams and attempt years.
- [ ] Generate and inspect a multi-exam plan through the supported five-year horizon.
- [ ] Complete daily tasks, record study sessions and verify dashboard/diagnostics.
- [ ] Open syllabus, materials, PYQ, practice, current affairs and notifications pages against populated data.
- [ ] Repeat on desktop and mobile browser widths.
- [ ] Verify a second account cannot access the first account's private plans, study logs, uploads or notifications.

### Academic data and AI
- [ ] Review the release population report and Phase 1–2 evidence report.
- [ ] Verify official source freshness and failures; do not bypass TLS validation.
- [ ] Verify per-exam syllabus, PYQ, answer-key and current-affairs coverage.
- [ ] Run independently adjudicated PYQ classification and RAG retrieval/citation gold sets.
- [ ] Verify generated study notes and practice questions cite eligible evidence and remain pending review where required.
- [ ] Confirm no candidate-facing workflow asks candidates to classify academic data manually.

### Agent runtime
- [ ] Confirm 18 recurring schedules are registered.
- [ ] Observe at least two scheduler ticks.
- [ ] Observe representative tasks transition through queued, leased and succeeded/retry states.
- [ ] Restart the backend container and verify schedule/task recovery.
- [ ] Confirm failed sources/providers are visible and retryable; no false success from empty/no-op consumers.

### Recovery and security
- [ ] Take PostgreSQL backup and archive the /app/data/documents directory in the same backup window.
- [ ] Restore both into a separate staging recovery target and verify document hashes/records.
- [ ] Verify secure cookies, exact CORS, OAuth callback if enabled, rate limits and secrets handling.
- [ ] Test rollback to the previous immutable web/backend image.
- [ ] Record PASS / FAIL / BLOCKED / NOT RUN with evidence links.

## 6. Backup and restore drill

The backend image includes PostgreSQL client utilities. Example backup commands, run only against the staging database and staging volume:

```bash
mkdir -p /app/data/backups
pg_dump "$DATABASE_URL" -Fc -f /app/data/backups/staging.dump
tar -czf /app/data/backups/documents.tar.gz -C /app/data documents
```

Restore only into a separate empty recovery database and recovery volume. Never test restore by overwriting the active staging database. Verify the database and document archive from the same backup window.

## 7. Scaling boundary

This combined staging service is intentionally single-instance. Do not scale it horizontally: local file paths and one attached volume are not shared across replicas. The next infrastructure prerequisite for split API/worker services is an S3-compatible storage adapter with private buckets, signed access, lifecycle policy, checksum verification and migration tooling. Once that is implemented and tested, deploy API, scheduler and worker as separate services and tune PostgreSQL connection budgets.

The billion-account/global multi-region architecture is not a v1 deployment requirement and is not certified by this staging setup.

## 8. Rollback and spend controls

- Use a dedicated Railway staging environment and staging branch.
- Set a spend cap/usage alert before provisioning. Hosting costs are usage-based and are not guaranteed to fit any advertised minimum.
- Never connect staging to production databases or production secrets.
- Roll back by redeploying the previous immutable image; do not reverse schema changes without a tested rollback/forward-repair plan.
- Restore backups only into staging recovery resources.
- Do not promote to production without a separate explicit release decision.

## 9. Not performed

No Railway account was connected, no project/service/database/domain was created, no spend was incurred and no user data was uploaded. This is a deployment runbook, not evidence of a live staging deployment.
