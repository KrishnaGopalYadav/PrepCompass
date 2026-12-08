# Phase 1–2 evidence generation and closure

This procedure creates evidence from the database currently running PrepCompass. It does not manufacture a PASS state or infer completeness from catalogue records.

## 1. Generate the live content and acquisition report

Run after the API has initialized the database schema:

```bash
cd backend
python scripts/phase12_evidence_audit.py \
  --database data/prepcompass.db \
  --target-year 2028 \
  --start 2025-12-01 \
  --end 2026-12-08 \
  --output ../artifacts/phase12-evidence-report.json
```

The JSON report includes the four exam-specific syllabus evidence summaries, source acquisition status, historical current-affairs archive month checks, base-material catalogue counts, document/question/answer-key counts, and the database snapshot. Run the same command against the staging database before release. Preserve the report with its database snapshot timestamp and commit SHA.

Interpretation rules:
- A source link is not acquired content.
- A discovered PDF is not an extracted question paper.
- An extracted question is not an approved PYQ.
- An unverified answer key must not contribute to scored mock results.
- A catalogue count is not proof of cycle-specific official syllabus completeness.
- An archive month marked checked-empty is not proof that the publisher issued no content.

## 2. Build a reviewed PYQ classification gold set

The starter file is `backend/data/benchmarks/pyq-classification-gold-set.json`. It is intentionally empty. Reviewers must add records with:
- exam_id and stable question_id/source locator;
- expected_topic_ids or expected_unmapped=true;
- predicted_topic_ids from the classifier run being evaluated;
- adjudicated=true only after two independent reviews and disagreement resolution.

Do not copy the model's prediction into expected_topic_ids. Keep scanned/OCR-noisy, ambiguous, state-specific, IFoS/ACF/RFO specialist, and out-of-taxonomy questions in the sample. Aim for at least 50 adjudicated records per exam before interpreting aggregate metrics.

Score it with:

```bash
python backend/scripts/score_pyq_gold_set.py \
  backend/data/benchmarks/pyq-classification-gold-set.json \
  --output artifacts/pyq-classification-benchmark.json
```

The evaluator reports exact-set accuracy and micro precision/recall/F1 overall and per exam. It refuses an empty or unadjudicated set. The sample size and sampling method must accompany any accuracy claim.

## 3. Current-affairs freshness and mapping evidence

Run the audit over a rolling 12-month window. For each source and month, record records_found, checked_empty, failed, or not_checked. Check:
- publisher URL and publication date are retained;
- duplicate canonical URLs/content hashes are not counted twice;
- each item has a separate relevance decision for each target exam;
- items with missing dates or unsupported source provenance are excluded from verified editions;
- an empty feed, disabled source, and failed fetch are distinct states.

The live report shows archive month coverage and stored item date range. It cannot prove publisher completeness when an archive has no feed or a disabled source; those sources remain explicitly not verified.

## 4. RAG evidence

Rebuild the knowledge index for a test account, then record index status and run a fixed query set per exam/stage. For every query, retain retrieved source IDs, source URL, exam/stage scope, citation validation result, and whether the system correctly abstained when evidence was insufficient. Test cross-account isolation with two accounts and private uploads. Retrieval metrics are not a substitute for citation correctness or source rights.

## 5. Fresh-install, browser and backup evidence

Use a clean Docker volume and a fresh database; do not reuse a developer's populated volume. Follow the candidate journey in the browser acceptance workflow, then manually verify:
- register/login/logout/session expiry;
- two-user planner, study log, mock and private document isolation;
- every primary route in loading, empty, error and populated states;
- responsive mobile/tablet/desktop layout;
- a complete timed mock and verified answer-key scoring;
- PostgreSQL plus document-store backup, restore, file hash equality and rollback.

CI browser and restore jobs are automated evidence, but a staging run with real configuration and non-empty user-owned documents is still required.

## 6. Release decision

Do not set Phase 1–2 to PASS until the live audit JSON, reviewed gold-set report, fixed RAG query report, fresh-install/browser record, staging backup/restore record, and manual UI acceptance record are attached to the release evidence. Use BLOCKED where credentials, real sources, a staging environment or human review are unavailable. Never replace BLOCKED with PASS to satisfy a release checklist.
