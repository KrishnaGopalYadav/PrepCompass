# PrepCompass Phase 1–2 end-to-end acceptance programme

Date opened: 2026-12-08  
Owner: Product owner / engineering  
Rule: Phase 1 and Phase 2 remain open until P0 tests have reproducible evidence. A green build is not a substitute for a live workflow test.

## Evidence states

- **PASS** — executed against the stated environment and supported by a test report, command output, screenshot, database comparison or other reproducible artifact.
- **FAIL** — executed and did not meet the expected result; link a defect and retest.
- **BLOCKED** — cannot run because a named dependency, credential or environment is unavailable.
- **NOT RUN** — no execution evidence exists yet.

Each result must record the commit SHA, environment, test account/data fixture, date, tester, expected result, actual result, evidence location and linked defect.

## Batch A — candidate core and application journey

| ID | Scenario | Expected result | Automation / evidence | Status at programme start |
|---|---|---|---|---|
| A-01 | Register and receive session cookie | Candidate is created; cookie is HttpOnly | Backend integration test; browser cookie inspection | Automated test added in PR |
| A-02 | Session expiry | Expired session is rejected even if browser still sends cookie | Backend integration test | Automated test added in PR |
| A-03 | Exam catalog and multi-exam setup | Four supported exam families are available and persist per candidate | Backend integration test | Automated test added in PR |
| A-04 | Generate a rolling plan | Configured candidate receives a non-empty plan and tasks | Backend integration test | Automated test added in PR |
| A-05 | Update a plan task | Status, actual minutes and notes persist | Backend integration test | Automated test added in PR |
| A-06 | Log study and inspect dashboard | Study log persists and dashboard totals reflect it | Backend integration test | Automated test added in PR |
| A-07 | Logout and login again | Protected routes reject logged-out user; data remains after re-login | Backend integration test | Automated test added in PR |
| A-08 | Cross-account isolation | Candidate B cannot see candidate A's plan or study records | Backend integration test | Automated test added in PR |
| A-09 | Desktop/mobile browser route sweep | Every primary route has valid populated, empty, loading and error states; no dead controls | Playwright/browser run with screenshots | NOT RUN — requires browser workflow and live app |
| A-10 | Accessibility and responsive behavior | Keyboard navigation, focus, labels, contrast and narrow viewport are usable | Browser automation + manual review | NOT RUN |
| A-11 | Clean installation | Fresh checkout starts API, frontend, worker and PostgreSQL with documented ports | Clean Docker Compose run log and health output | NOT RUN |
| A-12 | Session security in HTTPS staging | Secure, HttpOnly, SameSite cookie and exact CORS behavior | Staging browser/network evidence | BLOCKED — staging URL/configuration not provisioned |

### Batch A acceptance

The automated API journey is necessary but not sufficient. Batch A cannot be marked complete until A-09 through A-12 have evidence from a clean running environment and browser.

## Batch B — official content, acquisition and classification

| ID | Scenario | Expected evidence | Status |
|---|---|---|---|
| B-01 | Official source registry by exam/cycle/paper | Source URL, publisher, date, source status and coverage counts | NOT RUN |
| B-02 | Paper reconciliation | Available, missing, inaccessible and rights-restricted records distinguished by year/stage/paper | NOT RUN |
| B-03 | PDF extraction/OCR | Page count, extraction status, OCR confidence, page locators and quality exceptions | NOT RUN |
| B-04 | Classification benchmark | Gold-set accuracy/precision/recall by exam, stage, subject and topic | NOT RUN |
| B-05 | Difficult document layouts | Multi-column, tables, diagrams, math and scanned-page test evidence | NOT RUN |
| B-06 | Cross-exam mapping | One question may map to multiple exams with independent evidence | NOT RUN |
| B-07 | Reprocessing and confirmed mappings | Idempotent processing; confirmed mappings are not silently overwritten | NOT RUN |
| B-08 | Rights and approval gates | Unclear rights, identity or confidence remain excluded from candidate/scored use | NOT RUN |

Required coverage dimensions: UPSC CSE, UPSC IFoS, UPPSC PCS and UP ACF/RFO, by cycle, stage, paper, source, acquisition state, extraction state, classification state, approval state and assessment eligibility.

## Batch C — answer keys and assessments

- Create, start, resume, save, navigate, flag, submit and review a timed mock.
- Verify timer/deadline enforcement and duplicate-submit behavior.
- Verify only approved questions and official/provisional/corrected answer-key versions eligible under the policy are scored.
- Verify score, unanswered/incorrect counts, explanations and topic analytics.
- Verify candidate uploads, answers and attempts remain tenant-scoped.

Status: NOT RUN as an end-to-end browser acceptance test.

## Batch D — current affairs and knowledge workflows

- Execute scheduled source polling and record source health, retries and freshness.
- Verify deduplication by canonical URL/content hash.
- Verify one item can be mapped independently to multiple exams and syllabus topics with evidence.
- Verify daily/weekly/monthly editions include only approved source-backed items.
- Verify RAG citations resolve to real records and locators; insufficient evidence is explicit.
- Verify private documents and account data cannot leak into another candidate's results.

Status: NOT RUN against live source adapters and staging data. Keep Phase 3 implementation frozen until Phase 1–2 acceptance.

## Batch E — data reliability and release readiness

- Fresh database migrations and upgrade path.
- Backup PostgreSQL plus uploaded document storage.
- Restore into a separate disposable environment and compare record counts, document checksums and application behavior.
- Exercise rollback and recovery procedures.
- Verify logs, worker retries, health checks and no paid AI fallback.

Status: NOT RUN as a complete restore drill.

## Execution sequence

1. Merge the Batch A automated API journey only after CI passes.
2. Add Playwright browser coverage and run against a clean Docker Compose environment.
3. Close Batch A only after browser, responsive, clean-install and session-security evidence is attached.
4. Execute Batch B content coverage and gold-standard classification benchmark.
5. Execute Batch C timed assessment browser test.
6. Execute Batch D source freshness, exam mapping and retrieval tests.
7. Execute Batch E database + document restore and rollback drill.
8. Re-run all suites on one immutable acceptance commit; update the Phase 1–2 tracking issue with evidence links.
9. Close Phase 1–2 only when all P0 gates pass or the product owner explicitly waives a documented item.

## Important boundaries

- Candidate users select exams/attempt years, make planning decisions and log study. They must not manually classify syllabus or PYQs.
- Test fixtures must be synthetic or rights-cleared. Do not copy personal study data into staging.
- No public deployment, cloud spend, signing, or production changes are authorized by this test plan.
- Keep Phase 3 PR #54 unmerged until Phase 1–2 acceptance is recorded.
