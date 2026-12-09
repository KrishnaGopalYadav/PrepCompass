# Isolated PrepCompass environments

PrepCompass now supports two independent local Compose projects. They use the same
application images and schema, but have different PostgreSQL databases, named Docker
volumes, host ports, backend secrets files, and document/knowledge data directories.

| Property | Development | Release candidate |
|---|---|---|
| Compose project | `prepcompass-dev` | `prepcompass-release` |
| Database | `prepcompass_dev` | `prepcompass_release` |
| PostgreSQL host port | 5433 | 5434 |
| API host port | 8011 | 8012 |
| Web host port | 3011 | 3012 |
| Persistent app data | `.prepcompass/dev/data` | `.prepcompass/release/data` |
| Synthetic data policy flag | allowed | disabled |

## First-time setup

From the repository root:

```bash
bash scripts/prepcompass-env.sh init dev
bash scripts/prepcompass-env.sh init release
```

Each command generates a unique database password and creates a separate backend
environment file. Review the generated files and add the appropriate provider keys.
Do not copy development credentials or synthetic datasets into the release-candidate
environment.

Start either or both projects:

```bash
bash scripts/prepcompass-env.sh up dev
bash scripts/prepcompass-env.sh up release
```

Useful commands:

```bash
bash scripts/prepcompass-env.sh ps dev
bash scripts/prepcompass-env.sh logs release
bash scripts/prepcompass-env.sh config release
bash scripts/prepcompass-env.sh down dev
```

The projects can run simultaneously. Compose project names scope the containers,
network and named PostgreSQL volume; separate host ports and bind-mounted data roots
isolate each environment's uploaded documents, generated artifacts and local indexes.

## Safety rules

- Never run `docker compose down -v` against the release-candidate project unless
  intentionally destroying that environment and its database volume.
- Do not point both projects at the same external `DATABASE_URL` or data directory.
- Keep generated `.env.dev`, `.env.release`, and backend secret files out of Git.
- The release-candidate environment sets `PREPCOMPASS_ALLOW_SYNTHETIC_DATA=false`.
  This is an environment policy marker; each fixture/seed/import entry point must
  enforce it before synthetic data can be written. Do not treat the flag alone as
  proof that all existing seed paths are guarded.
- Apply schema migrations and source population separately to the intended database.
  Retain separate backups and audit reports for each environment.
- A successful Compose startup proves infrastructure isolation, not source coverage,
  classification quality, or release readiness.

## Existing local installation

The original default Compose project remains compatible with its previous ports and
database name. Do not delete its existing `prepcompass-postgres-data` volume. The new
projects use distinct project names and therefore create distinct volumes. To avoid
confusing the legacy default project with either new environment, use the helper
script for all new dev/release operations.
