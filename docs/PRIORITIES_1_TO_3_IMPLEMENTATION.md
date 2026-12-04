# Priority 1–3 implementation: adaptive planning, syllabus intelligence and exam monitoring

## 1. Five-year planning and repeat attempts

- The existing primary target-year planner remains bounded to the current year through five years ahead.
- The long-range roadmap now includes 12 monthly milestones for every roadmap year, quarterly objectives, annual completion gates and a monthly review instruction.
- A separate attempt register supports multiple years for the same exam without overwriting the primary target. Attempts can be marked planned, completed or withdrawn.
- Re-generating a rolling plan continues to version plans; superseded plans and completed task history are retained.
- Official approved examination dates are surfaced separately from estimated roadmap milestones. Estimated dates are never presented as official dates.

## 2. Syllabus monitoring and version control

- Syllabus catalogues remain cycle-specific and source-linked. A past-cycle syllabus is not silently promoted to a future attempt year.
- The official-source monitor checks UPSC examination and notification pages, UPPSC notice/calendar pages, the Gazette of India and MoEFCC.
- Machine-detected syllabus changes and topic additions/deletions/updates remain pending human review and require source evidence. Approved changes trigger a syllabus source review flag and a RAG refresh; they do not silently rewrite a user's plan.
- Re-check the official notice for the exact attempt year before relying on optional-subject rules, paper structure or topic wording.

## 3. Exam calendar and recruitment notice coverage

The scheduled monitor checks the following official source families:

- UPSC active examinations, examination calendar and examination notifications.
- UPPSC notifications/advertisements, official notice board and examination calendar.
- Gazette of India rules/notifications relevant to IFoS.
- MoEFCC forest-service and recruitment notices.

The existing notice pipeline recognises notification, application opening/closing, fee deadline, exam date, corrigendum, syllabus change, admit card, answer key and result events. Extracted dates are accepted only when supported by source evidence and remain pending review until approved. User deadline alerts are generated from approved notices and selected exam targets.

The worker runs an initial check at startup and repeats checks using `EXAM_INTELLIGENCE_POLL_SECONDS` (default 12 hours). A source can be rechecked from the worker; changed content is versioned by source snapshot and content hash.

## 4. Task-level learning resources and practice

Every generated daily planner task now links to a study pack containing:
- Free-access educational or government primary-source links selected by subject.
- A short study instruction.
- A three-question original formative practice test with explanations.
- Saved attempt history and a score summary.

Questions are explicitly labelled as PrepCompass original practice, not PYQs. Correct answers are withheld by the read endpoint and returned only after submission. Test attempts are scoped to the signed-in user and owned planner task.

Resource families include NCERT, Legislative Department, National Archives, RBI, Economic Survey, MoEFCC, Forest Survey of India, ICFRE, Geological Survey of India, DST, DARPG, PIB, PRS and official UPSC PYQ archives.

## 5. Verification limits

- The monitor detects changes; it does not guarantee that every government portal exposes every notice in machine-readable form.
- UPPSC pages may change their structure or publish documents through linked systems. Failed fetches remain visible as failures and are retried on later polling cycles.
- Resource links are study starting points, not a claim that a given book is mandatory for every exam/topic.
- Practice questions in this initial resource pack are short formative checks, not a substitute for verified PYQs, full-length mocks or expert-reviewed Mains evaluation.
- A human review step remains mandatory before an extracted deadline or syllabus change becomes authoritative.
