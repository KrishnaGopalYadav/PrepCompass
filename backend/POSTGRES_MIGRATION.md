# PostgreSQL runtime, migration and content backfill

PrepCompass now supports PostgreSQL 16 as its Docker runtime. SQLite remains available as a compatibility/test backend and as the read-only source for the one-time legacy import.

## 1. Configure local PostgreSQL

From the repository root:

```bash
cp .env.example .env
cp backend/.env.example backend/.env
```

The default local-only database is:
- Host port: `5433`
- Compose service: `db:5432`
- Database/user: `prepcompass`
- Local development password: `prepcompass_local_dev`

Change the password before exposing the database to any network. If you change `POSTGRES_PASSWORD`, also set a matching `DATABASE_URL` in the root `.env` file.

## 2. Back up the existing SQLite database

Do not remove `backend/data/prepcompass.db`. The migration command also creates a timestamped copy, but create an explicit backup first:

```bash
docker compose build api
docker compose run --rm --no-deps api python -m app.db_backup --sqlite-only --sqlite-path /app/data/prepcompass.db
```

The backup is written under `backend/data/backups/`.

## 3. Start PostgreSQL and import the SQLite records

```bash
docker compose up -d db
docker compose run --rm api python -m app.db_migrate --source /app/data/prepcompass.db
```

The importer:
- initialises the current application schema on PostgreSQL;
- copies tables in foreign-key dependency order;
- preserves source primary keys where the target schema supports them;
- skips rows already present, so it can be rerun;
- resets PostgreSQL serial sequences;
- records the migration in `schema_migrations`;
- compares source/target row counts and rolls back the target transaction on failure;
- creates a timestamped SQLite source backup before writing.

Review the printed table-by-table report. A larger target row count is permitted when the target already contained rows; the migration never deletes target records.

## 4. Start the full application

```bash
docker compose up -d --build
docker compose ps
curl http://localhost:8011/api/health
```

The API and current-affairs worker use the same `DATABASE_URL`. The PostgreSQL volume is named `prepcompass-postgres-data`; do not run `docker compose down -v` unless you intentionally want to destroy the database.

## 5. Back up PostgreSQL

```bash
docker compose exec api python -m app.db_backup
```

This creates a compressed custom-format `pg_dump` under `backend/data/backups/`.

To restore a PostgreSQL backup, stop the API and worker first, then run:

```bash
docker compose stop api current-affairs-worker
docker compose run --rm api python -m app.db_backup --restore /app/data/backups/your-backup.dump
docker compose up -d api current-affairs-worker
```

A PostgreSQL restore uses `pg_restore --clean --if-exists`; confirm the selected dump and target database before running it.

## 6. Roll back to the SQLite backup

Stop the API and worker. Restore the chosen SQLite backup:

```bash
docker compose stop api current-affairs-worker
docker compose run --rm api python -m app.db_backup --sqlite-only --restore /app/data/backups/your-sqlite-backup.db --sqlite-path /app/data/prepcompass.db
```

Set `DATABASE_URL=` (empty) in the root `.env` file to select the SQLite fallback, then recreate the API and worker:

```bash
docker compose up -d --build api current-affairs-worker
```

Keep the PostgreSQL volume and backups until the SQLite rollback has been checked.

## 7. Backfill the previous 12 months of current affairs

The importer uses the requested date window, source archive URLs, same-host link validation, publication dates, canonical-URL/content-hash deduplication and existing exam/topic mapping suggestions. It stores discoveries as `pending_review`; nothing is silently approved.

For the requested fixed window:

```bash
docker compose exec api python -m app.archive_backfill --start 2025-12-02 --end 2026-12-02
```

Registered primary sources:
- PIB Archives: `https://archive.pib.gov.in/archive2/erelease.aspx`
- RBI Press Releases archive: `https://www.rbi.org.in/scripts/FS_PressRelease.aspx`
- MoEFCC News and Highlights archive: `https://moef.gov.in/news-and-highlights-archive`
- Uttar Pradesh Information & Public Relations Department — Cabinet Decisions: `https://www.information.up.gov.in/hi_cabinet-decision-new.aspx`
- Uttar Pradesh Information & Public Relations Department — Press Releases: `https://www.information.up.gov.in/cm_press_release_details.aspx`

The report lists discovered/inserted records and month gaps per source. An empty month is not proof that no releases existed; it is a gap requiring archive verification. Some archive pages may require source-specific pagination or a manual review pass. Do not label the twelve-month archive complete until every source's monthly coverage has been checked.

The Current Affairs page supports date-range and exam filters. Approved records are indexed into the citation-backed study assistant; pending or rejected records are not.

## 8. Exam-content provenance

The official reference catalogue is available at `GET /api/exams/references`. It separates:
- official index links;
- individual cycle-specific paper records;
- paper structure/marks/duration/qualifying status;
- answer-key availability;
- syllabus topic crosswalks.

UPSC 2026 CSE/IFoS common preliminary papers are linked to their official PDF files. UPPSC PCS 2025 paper records link to the official View/Download targets; these remain pending review where the file endpoint could not be independently verified by the importer. UPPSC ACF/RFO remains linked to the official paper archive without fabricated cycle-specific paper rows.

Do not fill missing marks, duration, answer keys or optional-subject rules from assumptions. Register those values against the relevant exam-cycle notification and keep them pending review until checked.

## 9. Operational notes

- PostgreSQL is the default Docker runtime; setting `DATABASE_URL=` explicitly selects the SQLite fallback.
- SQLite is still used by unit tests when a test passes an explicit temporary file path.
- The PostgreSQL adapter covers the application's existing DB-API calls and uses PostgreSQL full-text search for the RAG index; SQLite continues to use FTS5.
- Schema versions are recorded in `schema_migrations`; existing schema-creation functions remain idempotent during the compatibility transition.
- AI routing remains free-only. This database work does not enable paid API fallback.
