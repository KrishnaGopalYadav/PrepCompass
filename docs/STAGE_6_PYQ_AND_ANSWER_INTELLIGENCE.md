# Stage 6 — PYQ and answer-writing intelligence

## Scope
Stage 6 adds catalogue-level PYQ trend analysis, timed mock-performance analytics and formative Mains answer feedback. It builds on the approved-question, answer-key snapshot and citation-backed knowledge foundations from earlier stages.

## PYQ trend analytics
- Aggregates human-approved questions by examination, stage, cycle year, paper metadata and taxonomy topic.
- Reports annual question counts, topic frequencies, question types and manually assigned difficulty labels.
- Keeps exam identities separate; UPSC CSE, IFoS, UPPSC PCS and ACF/RFO are never blended into a single topic frequency series.
- Untagged questions remain outside topic frequency counts.
- Trend counts describe the currently indexed catalogue only. They are not complete historical-paper guarantees, future predictions, or exam weightage claims.

## Timed performance analytics
- Mock response payloads can store explicit elapsed seconds for a question.
- Accuracy is calculated only from submitted responses scored against official/corrected answer-key snapshots.
- Topic, difficulty and question-type summaries report sample counts, accuracy and average time when available.
- Missing timing is left null. The system never estimates question time from response save timestamps.
- Completion duration at attempt level is shown separately from per-question time.

## Mains answer feedback
- Only human-approved written questions from Mains papers can be evaluated.
- Feedback evaluates five dimensions: question demand, relevance, analysis, structure, and evidence/examples.
- The free/local AI provider chain may generate feedback when relevant indexed study sources are retrieved.
- Citation IDs are validated against the retrieved chunk set before they are returned.
- If no relevant evidence or configured provider is available, the submission is stored as `needs_manual_review`; no fabricated numerical score is produced.
- The rubric is formative feedback, not an official UPSC/UPPSC marking scheme or prediction of examiner marks.
- Each evaluation is private to the submitting account.

## Adaptive learning integration
Stage 5 weekly proposals can now include a timed-practice action when at least three explicitly timed, scored responses for a topic average at least 150 seconds and topic accuracy is below 80%. This signal supplements existing weak-topic, spaced-revision and current-affairs evidence. It does not modify the rolling planner without proposal acceptance.

## API
- GET /api/intelligence/pyq-trends?exam_id=&stage=
- GET /api/intelligence/performance?exam_id=
- GET /api/intelligence/mains-questions?exam_id=
- POST /api/intelligence/mains-evaluations
- GET /api/intelligence/mains-evaluations?exam_id=&limit=

## Data and migrations
The migration adds `pyq_questions.difficulty_level`, `mock_responses.time_spent_seconds`, and the account-scoped `mains_answer_evaluations` table. Existing rows receive `unclassified` difficulty and null timing; no historical values are invented.

## Limitations and next steps
- Current PYQ frequencies are only as complete as the reviewed question catalogue.
- Difficulty labels are human-entered and require calibration.
- Per-question time is recorded for answer-save intervals; unanswered questions and time spent navigating away are not reconstructed.
- AI feedback quality depends on the retrieved evidence and free/local provider availability. Human review remains necessary.
- Next improvements could include answer version history, examiner-calibrated rubrics, question-demand tagging, richer answer-writing benchmarks and more robust timer heartbeats.
