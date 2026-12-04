# Five-year preparation and automated exam intelligence

## Planning horizon

The planner accepts attempt years from the current India calendar year through five years ahead. For example, during 2026 the selectable range is 2026–2031.

The strategic roadmap is annual and quarterly. The execution planner remains rolling (7–56 days) so the system can adapt to actual study completion and assessment results without generating thousands of fixed daily tasks years in advance.

A year/quarter objective is a planning estimate. The official cycle notification, syllabus, eligibility rules, age cut-off, application dates and examination dates take precedence.

## Scheduled background jobs

| Job | Default cadence | Behaviour |
|---|---:|---|
| Current-affairs feeds | 6 hours | Poll enabled official feeds; deduplicate and retain new records for editorial review |
| Current-affairs archive | 24 hours | Backfill the configured historical archive window |
| Current-affairs relevance refresh | 24 hours | Re-score suggested mappings against approved syllabus/PYQ evidence |
| Official exam-source monitor | 12 hours | Check UPSC active examinations, annual calendar and notification pages; check UPPSC notifications and notice board |
| Official PYQ PDF discovery | 24 hours | Discover allowlisted PDF links and infer exam/year/stage/paper metadata |
| Grounded RAG refresh | 24 hours | Rebuild user indexes from currently approved/permitted content |

The worker runs once at startup and then on the configured cadence. Intervals can be overridden through environment variables in Docker Compose.

## Official exam sources

- UPSC active examinations: https://upsc.gov.in/active-examinations/
- UPSC annual examination calendar: https://upsc.gov.in/examination-calendar/
- UPSC examination notifications: https://upsc.gov.in/exam-notification/
- UPPSC notifications: https://uppsc.up.nic.in/CandidatePages/Notifications.aspx
- UPPSC official notice board: https://uppsc.up.nic.in/

Only HTTPS requests to the configured UPSC/UPPSC hosts are accepted. Redirects outside the allowlist, non-HTML pages and oversized responses are rejected. Page text and official PDF-link metadata are hashed so AI extraction is run when content changes rather than on every poll.

## AI extraction and review

The free/local AI provider adapter extracts candidate:
- notification dates;
- application opening and closing dates;
- fee deadlines;
- examination dates;
- syllabus amendments and corrigenda;
- answer keys, results and admit-card events.

A proposed date must be parseable, appear in the quoted evidence excerpt, and be associated with an explicitly identified target examination. Notice links must remain on allowlisted official hosts.

All proposals start as pending_review. Approval makes official facts available to the roadmap, deadline-alert endpoint and grounded RAG. A possible syllabus amendment marks the current syllabus source as needing review; it does not silently rewrite syllabus nodes or claim a new syllabus is verified.

## PYQ and study-material refresh

The scheduled PYQ job discovers official PDF links and infers candidate exam, cycle year, stage, paper code, title, language and confidence from official labels and URLs. These remain candidates pending identity review. Discovery does not download PDFs, approve a paper's identity, grant storage rights or add questions to mocks.

After a paper is identity-reviewed and its rights basis is confirmed, permitted PDF content can be extracted. Extracted questions remain pending question review until approved. The daily RAG rebuild includes only approved PYQs and document pages whose rights permit indexing (or the signed-in user's own permitted upload).

Curated syllabus-to-resource links are indexed as navigation/relevance metadata. The linked publication itself is not automatically copied or indexed unless its text is separately available through an approved/permitted document.

## RAG refresh contents

The grounded index includes:
- syllabus nodes and their source provenance;
- curated study-resource link metadata;
- approved PYQs;
- permitted extracted document pages;
- approved current-affairs summaries;
- human-approved official exam notices.

Unreviewed notices, unapproved questions, uncertain mappings and permission-pending PDFs are excluded. The lexical index is refreshed daily. Optional local semantic embeddings remain dependent on the configured Ollama embedding service and are not silently represented as available when that service is offline.

## Deadline alerts and application safety

The exam-intelligence page displays approved application-opening, application-closing, fee and examination dates for selected exams. In-app urgency labels are:
- urgent: 0–3 days remaining;
- soon: 4–14 days remaining;
- upcoming: 15–180 days remaining.

These are in-app alerts, not guaranteed email, SMS or mobile push notifications. A candidate must still open the official notice and verify the details. PrepCompass does not submit applications, make declarations, upload personal documents or pay fees on a candidate's behalf.

## Known limitations

- UPSC publishes its annual calendar ahead of the examination year; exact future dates for years without an official calendar remain unknown.
- UPPSC pages may be session-dependent or intermittently unavailable. Failed checks are recorded and retried; no missing date is inferred.
- AI extraction can misread complex tables or corrigenda. Human review remains mandatory.
- Full official PYQ acquisition, scanned-PDF OCR validation, official answer-key ingestion and syllabus-tree revisions remain separate reviewable workflows.
- Email/SMS/push delivery, secure application-form prefill and candidate-approved form submission are not part of this milestone.
