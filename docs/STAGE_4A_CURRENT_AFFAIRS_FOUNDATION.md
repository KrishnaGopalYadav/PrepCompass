# Stage 4 — Current affairs source intelligence and revision

- PIB press releases and features plus RBI press releases and notifications are configured as RSS connectors. UPSC, UPPSC, MoEFCC and PRS remain curated reference sources pending official machine-feed verification.
- Six-hour local polling worker; idempotent ingestion and persistent job history. Discoveries remain pending review.
- Conservative keyword exam/topic suggestions with explicit mapping confirmation.
- Versioned daily, weekly and monthly edition storage, scoped by account, exam and date range.
- Per-user saved/read/revision state.
- Approved items enter the Stage 3 knowledge index with source URLs, publishers and exam/topic metadata.
- Generation uses existing free/local AI provider adapter only. No paid fallback.
- Rights guard: only feed metadata and short publisher summaries; no full article copying. Generated material must cite approved records and is study support, not an official statement.

Daily/weekly/monthly generation is exposed as an explicit operation and is not run automatically; this avoids silently creating unsupported editions when no approved source material exists. Publisher feed endpoints and terms can change; failed polls are recorded and retried next cycle.


Stage 4 UI includes a saved-item revision queue, per-user state, edition archive, and exact source links carried through generated editions. Confirmed syllabus topic IDs are checked against the shared GS taxonomy before storage.
