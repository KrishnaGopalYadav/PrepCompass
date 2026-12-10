# PrepCompass staging deployment runbook — Railway

**Date:** 10 December 2026  
**Target:** isolated staging only  
**Recommended first region:** Singapore, subject to actual account availability and latency checks  
**Status:** deployment plan prepared; no Railway resources have been provisioned.

## 1. Staging topology

Use a small single-region staging deployment. Keep PostgreSQL and Redis private.

| Component | Deployment | Notes |
|---|---|---|
| Web | Railway service built from frontend/Dockerfile | Build-time NEXT_PUBLIC_API_BASE_URL must point to the public HTTPS API domain |
| Backend runtime | Railway service built from repository root using backend/Dockerfile | Run app.staging_supervisor; binds the API and two background processes in one container |
| PostgreSQL | Railway managed PostgreSQL | Private DATABASE_URL reference only |
| Redis | Private Redis service | Cache only; PostgreSQL remains authoritative |

### Why the backend is combined in staging

Document/PDF paths currently use the local filesystem under /app/data/documents. The API and workers must see the same files. A Railway volume is attached to one service; the current code does not yet have an S3-compatible object-storage adapter.

For staging only, app.staging_supervisor runs:
1. FastAPI API;
2. one durable scheduler process (AGENT_WORKER_MODE=scheduler);
3. one durable worker process (AGENT_WORKER_MODE=worker).

Attach one persistent volume at /app/data to this combined backend service. All three processes then share the same filesystem. This is a bounded staging workaround, not the production scale-out topology. Do not horizontally scale this combined service. Before separating API and workers or adding multiple backend replicas, implement and test shared object storage and migrate document storage paths.

## 2. Repository build configuration

- Backend build context: repository root.
- Backend Dockerfile: backend/Dockerfile.
- Backend start command: python -m app.staging_supervisor.
- Backend target port: 8000. The supervisor reads the platform PORT variable and defaults to 8000.
- Attach persistent volume: /app/data.
- Frontend build context: frontend.
- Frontend Dockerfile: frontend/Dockerfile.
- Frontend build argument: NEXT_PUBLIC_API_BASE_URL=https://<staging-api-domain>.
- Frontend target port: 3000.

Do not set the backend build context to ./backend: the backend Dockerfile uses repository-root-relative COPY paths.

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

AI inference is optional for initial boot. If enabled, configure only approved free-inference providers, for example GEMINI_API_KEY and/or GROQ_API_KEY. Do not configure paid fallbacks. Ollama is not available merely because the local development configuration references host.docker.internal.

Keep SMTP, SMS and WhatsApp disabled until dedicated staging sender/provider credentials and explicit test-account consent are configured. Keep the rights-aware PDF reuse policy empty unless the exact source and reuse basis have been verified.

### Frontend build

Set NEXT_PUBLIC_API_BASE_URL at build time, not only as a runtime variable. It is embedded in the browser bundle.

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
