# Syllabus + approved-PYQ current-affairs relevance engine

## Purpose

Current-affairs items are stored once and independently mapped into the examination workspaces where they have a defensible syllabus connection. The engine replaces source-wide exam broadcasts and the previous shallow keyword rules with a transparent hybrid retrieval/scoring pipeline.

## Evidence inputs

1. **Versioned official syllabus catalogue** — reads the exam, stage, paper, syllabus-node title/description, source ID and source locator from `syllabus_nodes` and `syllabus_sources`. Explicit exam-to-paper relationships are encoded in the domain/paper crosswalk table in the engine. It does not silently promote a past notification cycle to a future cycle.
2. **Shared topic taxonomy** — reads the current GS taxonomy file and its specialist Forestry, Geology and Uttar Pradesh topic trees.
3. **Approved PYQ corpus** — reads only human-approved questions, their reviewed topic IDs, exam, cycle year, stage and paper code. Topic-tagged question vocabulary contributes a lexical similarity signal; annual/paper counts contribute a bounded descriptive salience signal.
4. **Story evidence** — title and publisher-provided summary are matched against topic labels, syllabus wording and curated domain-specific aliases. Matched phrases/tokens are retained for inspection.

## Scoring and output

For each supported exam and candidate topic the deterministic scorer combines:
- direct topic/alias phrase matches;
- overlap with taxonomy and official syllabus terms;
- overlap with vocabulary from approved, topic-tagged PYQs;
- a bounded logarithmic topic-frequency signal.

The engine keeps a small set of the strongest topic matches per domain and examination. Each exam mapping stores:
- confidence and relevance score;
- mapped taxonomy topic IDs;
- official syllabus node IDs, paper codes, stage, source ID and source locator;
- matched terms and per-topic evidence;
- approved PYQ support count and year/stage/paper distributions;
- classifier version and limitations.

The score is a relevance heuristic, not a probability that a topic will appear in a future paper. PYQ frequency is descriptive and never presented as a forecast.

## Exam distinctions

- **UPSC CSE:** maps to the CSE GS syllabus nodes and papers, including the appropriate Prelims and Mains paper contexts.
- **UPSC IFoS:** common GS current affairs are linked to the shared CSE Prelims screening syllabus; forestry and geology topics can additionally map to the specialist optional syllabus.
- **UPPSC PCS:** maps relevant GS topics to PCS papers and uses the Uttar Pradesh state-studies syllabus nodes when state-specific evidence is present.
- **UPPSC ACF/RFO:** common GS relevance is separated from Forestry/Geology optional relevance; UP-specific context is included only where supported.

Source-level exam eligibility remains a coarse guardrail; it is not treated as proof that every story from a publisher is relevant to every exam.

## Workflow and safeguards

- Feed ingestion runs the classifier immediately against the latest approved PYQ corpus and syllabus catalogue.
- The worker re-scores a bounded batch of auto-mapped pending/approved stories daily (500 by default) against the latest approved, topic-tagged PYQs. Oldest classifications are refreshed first so larger libraries rotate through batches.
- Existing suggested/unmapped records are reclassified once when the classifier version changes; a daily evidence refresh then keeps auto-mapped stories current as newly reviewed PYQs are added. Explicitly confirmed mappings are preserved.
- New classification metadata is persisted per exam in `current_affairs_exam_tags`, not copied into a single generic item tag.
- Refresh jobs are recorded as `relevance_refresh` in current-affairs job history; batch size and interval are configurable with `CURRENT_AFFAIRS_RELEVANCE_REFRESH_BATCH_SIZE` and `CURRENT_AFFAIRS_RELEVANCE_REFRESH_SECONDS`.
- News remains pending editorial review. Classification never approves, verifies, or publishes the factual claims in a story.
- Unmatched stories are not broadcast.
- No paid AI provider is required. The classifier is deterministic, auditable and available even when all AI providers are unconfigured.

## Coverage status

Authenticated endpoint: `GET /api/current-affairs/relevance/status`.

It reports syllabus-node counts, indexed paper counts, indexed cycle counts and approved PYQ question counts separately for each exam. A low or zero PYQ count means that exam's learned vocabulary/frequency evidence is sparse; it does not imply that the examination has no syllabus relevance.

## Known limitations / next calibration

- The seeded syllabus catalogue is an outline baseline, not a complete transcription of every clause. The source cycle is surfaced with every mapping; refresh it against the applicable official cycle before final exam planning.
- PYQ learning is limited by the coverage and accuracy of human-reviewed question tags. Untagged, pending and rejected questions are excluded.
- The deterministic scorer should be calibrated against a human-labelled validation set containing both relevant and irrelevant current-affairs stories for all four exams.
- Domain-specific aliases and paper crosswalks should be expanded only with syllabus or PYQ evidence, not to force a desired mapping.
- Topic frequency must never be interpreted as a future-paper prediction or a guarantee of weightage.
