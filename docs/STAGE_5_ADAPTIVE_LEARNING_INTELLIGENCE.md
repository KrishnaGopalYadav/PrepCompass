# Stage 5 — Adaptive learning intelligence

## Objective
Use learner-specific, verified assessment evidence and revision behaviour to recommend a manageable weekly focus. Preserve existing rolling plans and require explicit acceptance before creating adaptive focus tasks.

## Evidence rules
- Only submitted mock attempts count.
- Only scored responses with official or corrected answer-key snapshots count.
- The underlying PYQ question must be human-approved and carry taxonomy topic IDs.
- Topic evidence is partitioned by user, examination and topic. UPSC CSE performance is not silently blended with IFoS or UPPSC performance.
- Study-session minutes and planner completion are displayed as context, never substituted for demonstrated question performance.

## Topic mastery
The engine recomputes topic aggregates from the response ledger. It reports attempts, correct/incorrect counts, raw accuracy, confidence and a confidence-adjusted score. Confidence is a transparent sample-size heuristic: n/(n+5). The score shrinks small samples toward a neutral 60 baseline; it is a prioritisation signal, not a calibrated probability or official mastery measure. Fewer than five responses are labelled insufficient_data.

## Spaced revision
A lightweight SM-2-inspired schedule is stored per user/exam/topic. Recall quality 0–5 adjusts the next interval; ratings below 3 reset the interval to one day. Each review creates a history event. Recording a revision stores a timestamp so a page refresh cannot accidentally move its due date.

## Current-affairs coverage
Approved current-affairs items from the previous 30 days are grouped by confirmed exam/topic mappings. Per-user read state is used to identify unread items. Weekly proposals can include a current-affairs review task; unapproved items are never included.

## Weekly adaptation
The engine prioritises topics with at least three scored responses and a confidence-adjusted score below 75, then due revisions, then mapped unread current affairs. If there is not enough evidence, it proposes a clearly labelled evidence-building practice action instead. Proposals are saved per user and must be accepted or rejected. Acceptance creates separate adaptive focus tasks, distributed across the user's configured study days in the proposal week; it does not overwrite or supersede the rolling planner.

## API
- GET /api/learning/overview
- POST /api/learning/revisions
- POST /api/learning/weekly-proposals
- POST /api/learning/weekly-proposals/{proposal_id}/decision
- PATCH /api/learning/focus-tasks/{task_id}

All endpoints require authentication and are user-scoped. Revision topic IDs are checked against the current GS taxonomy and exam IDs against the exam catalogue.

## UI
The Adaptive learning workspace provides topic mastery by exam, current-affairs coverage, due revisions with recall-quality input, weekly proposals with accept/reject, and accepted focus-task progress.

## Limitations and next work
- This is deterministic evidence-based adaptation, not an autonomous agent or prediction of exam success.
- Topic mastery quality depends on question review, answer-key quality, topic tagging and sample size.
- Current-affairs coverage measures approved mapped items marked read, not verified comprehension.
- Descriptive Mains answer evaluation, time-per-question analytics, topic-level PYQ frequency/trends, paper-specific weightage, and a daily calendar allocation of accepted focus tasks remain future work.
- The weekly proposal is a separate dated focus layer and does not modify the user's existing rolling plan.
