# Release-candidate database population runbook

## Purpose

Use a real PostgreSQL database populated from publisher-owned or official sources for
the Phase 1–2 evidence audit. Do not use synthetic fixtures as release evidence.

## Official acquisition catalogue

PrepCompass already registers source records in `app.resource_catalog.SOURCES` and
current-affairs feeds in `app.current_affairs.SOURCES`. The initial acquisition set
includes:

| Domain | Official entry point | Primary use |
|---|---|---|
| UPSC question papers | https://www.upsc.gov.in/exam-documents/question-papers/ | Current CSE/IFoS papers |
| UPSC historical papers | https://www.upsc.gov.in/archived-exam-documents/question-papers/ | Historical PYQ discovery |
| UPSC previous exam details | https://upsc.gov.in/previous-exam-details/ | Papers, answer keys, notices and cut-offs |
| UPPSC previous papers | https://uppsc.up.nic.in/OuterPages/PreQuesPapers.aspx?ID=PrevQues | PCS/ACF/RFO paper discovery |
| UPSC notifications | https://upsc.gov.in/examinations | Official cycle scheme, eligibility and syllabus |
| UPPSC notices | https://uppsc.up.nic.in/ | Recruitment advertisements and corrigenda |
| PIB archive | https://archive.pib.gov.in/ | Government releases; archive is searchable by year/month/ministry |
| RBI publications | https://www.rbi.org.in/scripts/Publications.aspx | Annual, monthly, quarterly and thematic reports |
| RBI data | https://data.rbi.org.in/ | Official macroeconomic time series |
| MoEFCC annual reports | https://moef.gov.in/index.php/annual-reports | Environment, biodiversity and forestry |
| India State of Forest Report | https://www.fsi.nic.in/reports-publications | Forest and tree-cover evidence |
| Economic Survey | https://www.indiabudget.gov.in/economicsurvey/ | Economy, agriculture, climate, social sector and governance |
| Open Government Data | https://www.data.gov.in/ | Dataset discovery; observe dataset-specific licence |
| NCERT textbooks | https://ncert.nic.in/textbook.php | Foundational learning links; do not redistribute copyrighted books |

The UPSC portal provides a live question-paper catalogue and a separate historical
archive. Its previous-exam-details portal includes question papers, answer keys,
cut-offs and notices. UPPSC exposes exam/year/paper filters and a visible historical
paper list. PIB states that its searchable archive contains official releases from
1947 onward. RBI, MoEFCC and the Economic Survey provide authoritative reference
material for the economy and environment domains.

## Run against the release-candidate PostgreSQL database

Run from `backend/` after the application migrations and baseline schema setup:

```bash
export DATABASE_URL='postgresql://...'
python scripts/populate_release_database.py --target-year 2028
```

The script is idempotent and can be rerun. It:
1. Seeds the existing official source and current-affairs registries.
2. Discovers official publisher pages and linked document metadata.
3. Ingests enabled RSS/Atom current-affairs feeds.
4. Attempts a rolling 365-day archive backfill for configured archive sources.
5. Refreshes automatic exam/topic mappings.
6. Runs deterministic/free-local AI source classification.
7. Writes a combined acquisition and Phase 1–2 evidence report to
   `artifacts/release-database-population.json`.

Options:

- `--database`: explicit PostgreSQL URL or SQLite path.
- `--start YYYY-MM-DD` and `--end YYYY-MM-DD`: archive window.
- `--skip-archive`: skip historical archive crawling.
- `--source-batch N`: maximum registered official sources per acquisition pass.
- `--classify-limit N`: maximum documents classified in one pass.
- `--output PATH`: report destination.


## Evidence report interpretation

The Phase 1–2 audit now includes an `original_study_materials` section with each
first-party module's path, word count, exam mappings, canonical topic IDs and source
provenance. It also reports per-exam seed counts and explicit quality indicators.
This is a seed-library inventory, not a claim of complete syllabus coverage. Review
module depth and topic gaps before treating the material base as adequate. The audit's
default historical window is rolling 365 days; pass `--start` and `--end` to reproduce
a fixed reporting period.

## Important rights and source-integrity rules

- Government hosting does not automatically mean a PDF or HTML text may be copied into
  a shared RAG corpus. Keep content `link_only` unless item/document-level reuse rights
  have been checked and a rights policy has been configured.
- The pipeline stores source URL, publisher, timestamps, hashes and classification
  provenance. It does not invent missing paper years, answer keys or PYQ records.
- PYQ PDF discovery is not the same as extraction and verified question-level mapping.
  The UPPSC portal's filters and visible expiry windows mean discovery must be rerun.
- Current-affairs feed/archive ingestion does not auto-approve material for candidates.
  Editorial review and source validation remain separate from automatic exam/topic tags.
- A successful script exit does not certify release readiness. Review the report's
  month-by-month coverage, per-exam PYQ counts, rights-cleared page counts, missing
  sources and gold-set classification scores.

## Operational prerequisites / limits

The population command requires network access from the environment running the
backend, a migrated and writable database, and configured free/local AI providers for
AI-assisted classification. It cannot connect to a developer's laptop database from
GitHub Actions or from this assistant's environment. Run it in the environment that
hosts the release-candidate PostgreSQL instance, then retain the generated report as
the release evidence artifact.
