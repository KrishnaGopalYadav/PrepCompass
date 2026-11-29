# Stage 4A — Current-affairs source registry and discovery

This increment establishes the source acquisition and editorial-review foundation; it does not yet claim to generate daily briefs or magazines.

## Delivered
- Curated registry: PIB, UPSC, UPPSC, MoEFCC, RBI and PRS.
- PIB is the only enabled feed connector in this first increment. Other sources remain reference-only until their feed endpoints and access conditions are verified.
- HTTPS exact-host allowlisting, no arbitrary URL input, redirects rejected, 2 MB response limit and 100-entry limit.
- RSS/Atom parsing, safe-host link filtering, HTML sanitisation, stable deduplication and publication timestamps.
- All discovered items enter pending_review and are excluded from trusted RAG until explicit review.
- Authenticated API and a Current affairs page for discovery and editorial approval.

## API
- GET /api/current-affairs/sources
- POST /api/current-affairs/sources/{source_id}/discover
- GET /api/current-affairs/items?status=pending_review|approved|rejected|all
- POST /api/current-affairs/items/{item_id}/review with decision=approved|rejected and optional note.

## Safeguards
No user-supplied URL fetching, redirects, full article copying or automatic promotion into the knowledge index. Publisher content remains untrusted candidate metadata until a person checks the original source. Secondary sources are explicitly labelled.

## Next increments
1. Verify and add more official feeds with health/retry controls.
2. Add exam/syllabus topic mapping suggestions with human confirmation.
3. Generate cited daily GS briefs and immutable weekly/monthly editions from approved records.
4. Index approved current-affairs records into Stage 3 RAG.
5. Generate practice questions while clearly separating AI-generated items from official PYQs.
6. Add an idempotent local worker and visible job history.

Backend tests cover seeding, parsing, sanitisation, external-host rejection, idempotency, pending-review defaults and reference-only source protection. CI covers backend tests and frontend production build.
