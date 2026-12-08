# PrepCompass staging deployment runbook — Railway recommendation

Date: 2026-12-08  
Target: **staging only**  
Recommended provider: **Railway**, subject to owner approval of account, spend limit and region.

## Why Railway for the first staging environment

- Supports repository/Dockerfile deployments and separate services for API, frontend and scheduled/background workers.
- Supports managed PostgreSQL and private service-to-service networking.
- Supports persistent volumes for uploaded files and isolated persistent environments for staging vs production.
- Offers a Singapore region, which is a sensible first latency choice for an India-based test cohort.
- Current Hobby pricing has a $5/month minimum usage charge with $5 usage credits included; actual use is metered and can exceed this. Set a hard budget alert/limit before provisioning. This is not a promise that the whole PrepCompass stack will fit in $5.

Official references:
- Pricing: https://railway.com/pricing
- Services and Dockerfile deployment: https://docs.railway.com/services
- PostgreSQL: https://docs.railway.com/databases/postgresql
- Persistent volumes: https://docs.railway.com/volumes
- Regions (Singapore): https://docs.railway.com/deployments/regions
- Environments: https://docs.railway.com/environments

## Proposed staging topology

| Service | Source / command | Network | Persistence |
|---|---|---|---|
| `web` | GitHub repo, frontend Dockerfile, build arg `NEXT_PUBLIC_API_BASE_URL=https://<staging-api-domain>` | Public HTTPS | No user-data volume |
| `api` | GitHub repo root context, `backend/Dockerfile`, uvicorn on 8000 | Public HTTPS | `/app/data` only if file storage remains local |
| `current-affairs-worker` | Same backend image, command `python -m app.current_affairs_worker` | Private | Must access the same durable content store as API |
| `postgres` | Railway managed PostgreSQL | Private only | Provider-managed database storage/backups |

Use the Singapore region for all services and database where supported. Do not expose PostgreSQL publicly.

## Required staging variables

### API
- `DATABASE_URL`: Railway reference to the staging PostgreSQL `DATABASE_URL`.
- `COOKIE_SECURE=true`.
- `FRONTEND_URL=https://<staging-web-domain>`.
- `BACKEND_URL=https://<staging-api-domain>`.
- `ALLOWED_ORIGINS=https://<staging-web-domain>`.
- `PORT=8000` (configure service target port consistently).
- `APP_VERSION`, `MINIMUM_SUPPORTED_APP_VERSION`, `RELEASE_CHANNEL=staging`.
- Google OAuth callback updated to the public staging API callback if OAuth is tested.
- Free-only AI keys only if staging AI evaluation is enabled; do not configure paid fallbacks.
- SMTP / notification credentials remain disabled unless a dedicated staging sender and explicit consent are configured.

### Frontend build
- `NEXT_PUBLIC_API_BASE_URL=https://<staging-api-domain>` must be supplied at **build time**. It is embedded in the Next.js browser bundle; setting only a runtime variable is not enough.

### Worker
- Same staging `DATABASE_URL` and content-store configuration as API.
- Worker start command: `python -m app.current_affairs_worker`.
- Keep ingestion cadences conservative in staging to avoid unnecessary external requests.

## Pre-deployment blockers

1. **API image workflow context:** backend Dockerfile COPY paths are repository-root-relative. The release workflow was using `context: ./backend`, which cannot satisfy those paths. A fix is proposed in the isolated PR; verify CI actually builds the API image before merging.
2. **Frontend API URL:** current local Compose build bakes localhost:8011. Build the staging web image with the staging API URL and verify from an external browser.
3. **File persistence and backups:** `db_backup.py` backs up PostgreSQL/SQLite, not uploaded PDFs or generated files. Identify all file paths and implement object-store/file backup before claiming recovery readiness. Railway volume attachment to a single API service is not automatically shared with a separate worker; prefer S3-compatible object storage for files shared by API and worker.
4. **Migrations:** run migration/pre-deploy only against the isolated staging database; verify idempotence and restore before schema changes.
5. **Security:** secure cookies, exact CORS, OAuth callback, no dev passwords, no committed secrets, API rate limits, no public DB, synthetic test data only.

## Deployment sequence

1. Owner creates Railway account/project and approves spend cap; create a separate persistent `staging` environment.
2. Select Singapore region; add PostgreSQL and services. Connect GitHub repo to a staging branch, not `main` or production.
3. Set variables through Railway's secret/variable UI; do not commit values to Git.
4. Build API with repository root as context and `backend/Dockerfile`; build frontend with staging API URL at build time.
5. Configure worker command and durable shared file/object storage.
6. Run migrations against staging DB; seed only synthetic test data.
7. Generate HTTPS domains; set exact CORS, frontend/backend URLs and secure cookies.
8. Verify API health, release metadata, registration/login/logout, account isolation, planner, syllabus, PYQ review, timed assessment, current affairs, RAG citations, uploads and worker activity.
9. Run PostgreSQL + object-store backup and restore drill; test rollback to prior immutable image.
10. Record staging sign-off. Do not promote to production without separate approval.

## Rollback

- Redeploy the prior immutable API and web image tags.
- Do not reverse a schema migration unless a tested down migration or backward-compatible rollback is available.
- Restore staging PostgreSQL and object-store snapshot only into the staging environment.
- Verify health, login and core workflows after rollback.

## Not performed

No Railway account was connected, no project/service/database/domain was created, no spend was incurred, and no user data was uploaded. This file is a deployment plan, not evidence of a live staging deployment.
