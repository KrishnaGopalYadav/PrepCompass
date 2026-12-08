# Verified syllabus catalogue — implementation notes

## Purpose

This milestone replaces the planner's assumption that one generic topic list represents four different examinations. It introduces versioned syllabus sources, stage/paper outline nodes, explicit cross-exam relationships and account-scoped optional-subject choices.

The catalogue is a **source-linked outline baseline**, not a complete transcription of every syllabus paragraph. It is deliberately marked incomplete. It must not be used to claim 2028 coverage or to generate a final exam-ready plan until the applicable 2028 notifications and the full syllabus have been verified and imported.

## Seeded source records

| Examination | Source cycle | Source | Trust status |
|---|---:|---|---|
| UPSC CSE | 2026 | [UPSC Examination Notice No. 05/2026-CSE](https://www.upsc.gov.in/sites/default/files/Notif-CSP-2026-Engl-060226Rev.pdf) | Official UPSC publisher |
| UPSC IFoS | 2026 | [Indian Forest Service Examination Rules, Gazette of India](https://egazette.gov.in/WriteReadData/2026/269830.pdf) | Official Gazette publisher |
| UPPSC PCS | 2025 | [Advertisement A-1/E-1/2025 copy](https://cdn-images.prepp.in/public/image/View_Enclosure_UPPSC_Notification_0117f86afb1e60c16a0cb18a0b7c74e3.pdf) | Third-party-hosted copy of the notice; cross-check against UPPSC |
| UPPSC ACF/RFO | 2025 | Same combined notice, including Appendices 3, 5 and 6 | Third-party-hosted copy of the notice; cross-check against UPPSC |

UPPSC's official [Commission portal](https://uppsc.up.nic.in/Home) and its [previous-year question paper index](https://uppsc.up.nic.in/OuterPages/PreQuesPapers.aspx?ID=PrevQues) are included as the publisher verification route. The seeded PDF is not hosted on the Commission domain, so the record says `official_document_copy_mirrored`, not `official_publisher`.

The 2026 UPSC sources and 2025 UPPSC source are not a substitute for the applicable 2028 notification. Source cycle, publication date, source URL and verification status are stored separately from syllabus nodes.

## Catalogue structure

- `syllabus_sources`: exam, cycle, title, publisher, source URLs, publication date, trust status and notes.
- `syllabus_nodes`: stage, paper, parent node, topic heading, description, sort order and source locator.
- `syllabus_crosswalks`: explicit relationships between nodes, with a rationale. Similar wording alone does not create a crosswalk.
- `optional_subject_catalog`: source-cycle list of selectable optional subjects.
- `optional_subject_conflicts`: prohibited combinations represented as data.
- `candidate_optional_subjects`: private selections per account and examination.

## Exam-specific handling

### UPSC CSE
- Preliminary GS Paper I and qualifying GS Paper II are represented separately.
- Mains Essay, GS I–IV, optional subject papers, qualifying language papers and interview are represented as distinct nodes.
- Candidate selects one optional subject. Sociology is included in the optional catalogue.
- Literature optionals are represented by individual language choices.

### UPSC IFoS
- Preliminary screening is explicitly mapped to the Civil Services Preliminary Examination.
- Mains General English and General Knowledge are separate from the two optional subjects.
- Candidate selects two optional subjects from the 14 listed in the 2026 Gazette rules.
- Prohibited subject combinations are enforced server-side.

### UPPSC PCS
- Preliminary GS I and GS II are separate.
- Mains General Hindi, Essay and GS I–VI are separate.
- PCS does not use an optional-subject selection in this 2025 scheme.

### UPPSC ACF/RFO
- The 2025 notice's common preliminary syllabus is cross-linked to the PCS preliminary syllabus.
- Mains General Hindi/Essay, two General Studies papers and two optional subjects (two papers per subject) are represented.
- Candidate selects two optional subjects from the seeded 2025 list; prohibited combinations are checked server-side.
- Optional subject choices are not inferred from the user's degree or presumed eligibility.

## Explicit crosswalks

Only source-backed relationships are seeded:
- IFoS screening uses the Civil Services Preliminary Examination, including the qualifying CSAT paper.
- UPPSC 2025 Appendix 3 is the common preliminary syllabus for PCS and ACF/RFO.

These relationships mean the candidate can share study preparation for that component. They do not mean every topic, exam weighting, paper format or later-stage requirement is identical.

## API

All endpoints require an authenticated session.

- `GET /api/syllabus/catalog?exam_id=upsc_cse&cycle_year=2026&stage=preliminary`
- `GET /api/syllabus/optional-subjects?exam_id=upsc_cse`
- `PUT /api/syllabus/optional-subjects` with `{"exam_id":"upsc_cse","subjects":["sociology"]}`
- IFoS and ACF/RFO require exactly two distinct optional subjects; CSE requires exactly one.
- Unknown subjects and prohibited pairs are rejected.

The frontend browser is at `/syllabus`. It exposes the source-cycle warning, source-document links, stage filters and optional-subject selector. The syllabus navigation in the planner links to this page.

## Limitations and next work

1. Obtain and verify the 2028 CSE, IFoS, PCS and ACF/RFO notifications when published.
2. Verify the UPPSC 2025 PDF against a Commission-hosted copy before treating its syllabus as authoritative.
3. Transcribe all syllabus subclauses into atomic topic nodes and capture exact appendix/section/page references.
4. Import full Forestry and Geology syllabi separately for IFoS and ACF/RFO; do not assume the wording or coverage is interchangeable.
5. Add the complete CSE optional-subject syllabus tree and the remaining optional-subject topic trees as needed.
6. Add official resource records and PYQ links with source, publication year and syllabus-node mappings.
7. Add user-facing syllabus completion evidence and progress tracking.
8. Update the plan engine to schedule only the candidate's selected optional subjects and verified syllabus nodes. The current deterministic starter-topic plan remains provisional and is not yet replaced by this catalogue.

## Safety of planning data

This phase does not automatically rewrite existing plan tasks or mark any syllabus as completed. Existing plan history is preserved. Source records are seeded idempotently. A new official source cycle should be added as a new version, not silently overwrite a prior cycle.

## Granular syllabus decomposition update (2026 source baseline)

The syllabus catalogue now includes editorial study subdivisions for:
- CSE CSAT: comprehension, communication, reasoning, decision-making, mental ability, numeracy and data interpretation.
- CSE General Science: foundational physics, chemistry, biology, human health, biotechnology, space science and everyday science.
- IFoS Forestry: seed technology, nursery and tending, participatory forestry, forest hydrology, ecology, tree improvement, remote sensing, forest engineering, utilisation, pests/diseases, wildlife habitat, forest economics and legislation.

These are planning and PYQ-mapping units derived from broad official headings. They are **not represented as verbatim official syllabus subclauses** or official paper numbering. The source cycle remains 2026 for UPSC. Resource links are curated starting points, not a claim that a topic's reading list is complete.

### UPPSC source-verification status

The PCS and ACF/RFO 2025 source records remain marked `official_document_copy_mirrored`. The Commission portal and its previous-paper index are verified discovery endpoints. The official index lists PCS 2025 Prelims GS-I/GS-II and Mains GS-I–GS-VI papers. A Commission-hosted ACF/RFO Mains application-instruction PDF was located, but it is not the detailed syllabus notice. The mirrored detailed syllabus PDF has not yet been matched to a Commission-hosted syllabus copy. The catalogue therefore must not upgrade its trust status or present the mirrored file as an official-hosted PDF. Future source acquisition should record the exact Commission URL, retrieval date, checksum and document identity before changing the status.


## IFoS Geology granular expansion (2026 official UPSC notice)

The 2026 IFoS official UPSC-hosted notice is the source-cycle authority for the Geology optional. The expanded catalogue separates the two papers.

- **Paper I:** General Geology; Geomorphology and Remote Sensing; Structural Geology; Palaeontology; Stratigraphy and Geology of India; Hydrogeology and Engineering Geology.
- **Paper II:** Mineralogy; Igneous and Metamorphic Petrology; Sedimentology; Economic Geology; Mining Geology; Geochemistry and Environmental Geology.

Editorial study units decompose these headings into earth origin and geodynamics, seismicity, plate tectonics, landforms, remote sensing/GIS, structural fabrics, fossil groups, Indian stratigraphy, aquifers and groundwater management, crystallography, optical mineralogy, petrology, sedimentary facies, ore genesis, mineral deposits, prospecting, reserve estimation, geochemistry, hazards and pollution. They are planning and PYQ-classification units, not verbatim official subclauses or additional paper headings. The [UPSC-hosted IFoS 2026 notice](https://upsc.gov.in/uploads/2026/05/Indian-Forest-Service-Preliminary-Examination-2026-through-CSP-Examination-2026-Notice-E.pdf) remains the source authority.

## UPPSC evidence record refresh

- The official [UPPSC notifications/advertisements page](https://uppsc.up.nic.in/CandidatePages/Notifications.aspx) is the current advertisement discovery endpoint. A live page check on 3 December 2026 showed other 2026 advertisements, but not a current PCS/ACF-RFO syllabus notice in the visible rows.
- The official [UPPSC previous-paper index](https://uppsc.up.nic.in/OuterPages/PreQuesPapers.aspx?ID=PrevQues) lists PCS 2025 Prelims GS-I/GS-II and Mains papers including GS-I–GS-VI. This verifies the question-paper index and paper listings, not detailed syllabus wording.
- The PCS/ACF-RFO detailed syllabus copies remain marked official_document_copy_mirrored. No official-hosted detailed syllabus PDF was located in this check. No mirrored copy has been promoted to official-hosted status.


## UPPSC PCS 2026 evidence refresh (4 December 2026)

- The UPPSC homepage currently lists a notice for Advertisement **A-1/E-1/2026**, Combined State / Upper Subordinate Services (PCS) (General/Special Recruitment) Preliminary Examination 2026. Official portal: https://uppsc.up.nic.in/
- The accessible full advertisement copy identifies Advertisement A-1/E-1/2026, dated 25 June 2026, and contains the preliminary syllabus in Appendix 3 and the mains syllabus in Appendix 4: https://sdsvm.in/wp-content/uploads/2026/11/uppsc-pcs-2026-notification-advt-a-1-e-1-2026.pdf
- Appendix 3 lists GS-I topics (current events; Indian history and national movement; India/world geography; polity and governance; economic and social development; environmental ecology, biodiversity and climate change; general science) and GS-II topics (comprehension, communication, reasoning, decision making, mental ability, elementary mathematics, General English and General Hindi).
- The syllabus catalogue now records a separate 2026 PCS preliminary baseline and granular taxonomy-linked study subdivisions. These subdivisions are editorial planning aids, not verbatim official clauses.
- **Verification limitation:** the full PDF currently accessible for detailed syllabus extraction is hosted on a third-party mirror, not the UPPSC domain. The Commission's homepage corroborates the advertisement number and examination, but does not independently authenticate every syllabus page. The 2026 syllabus source therefore remains `official_document_copy_mirrored`; do not treat it as a Commission-hosted PDF.
- The 2025 PCS and ACF/RFO syllabus records remain separately versioned. The PCS 2026 advertisement is not evidence of a 2026 ACF/RFO recruitment syllabus. The latter remains on its 2025 mirrored baseline pending an applicable official notice.

## PYQ topic coverage semantics

The authenticated endpoint `GET /api/syllabus/pyq-coverage` reconciles taxonomy-linked syllabus nodes with questions currently stored in PrepCompass. It reports nodes with/without mapped PYQs, questions without a matching taxonomy tag, documents without stored answer-key versions, and catalogue nodes not yet linked to the taxonomy. Coverage describes the local corpus only: an empty node is not proof that an official PYQ does not exist. Suggested/extracted mappings remain pending review and are not counted as approved questions.


## UPPSC ACF/RFO cycle status (4 December 2026)

- The official UPPSC Examination Calendar 2026 lists the **Assistant Conservator of Forest / Range Forest Officer Services Main Examination 2025** in July 2026. Official calendar: https://uppsc.up.nic.in/CMS/Examination/EC.pdf
- This is evidence that the 2025 ACF/RFO recruitment cycle continued into the 2026 examination calendar; it is **not** evidence of a new 2026 ACF/RFO recruitment notification or a replacement syllabus.
- Keep the 2025 ACF/RFO syllabus and optional-subject structure tied to the 2025 advertisement. The PCS A-1/E-1/2026 notice is a separate PCS-only baseline and must not be applied to ACF/RFO.
- The detailed ACF/RFO 2025 advertisement copy remains mirrored; the official calendar confirms the cycle and exam scheduling, not the detailed syllabus text.


## Automatic syllabus source monitoring and version history

The catalogue now records immutable, content-hashed catalogue snapshots after the
hierarchy and taxonomy crosswalks have been seeded. Re-running the seed is idempotent;
a changed source record or hierarchy creates a new version rather than replacing the
previous snapshot. These are catalogue snapshots, not a claim that the source PDF
itself has been downloaded or fully transcribed.

The background worker checks HTTP metadata for official-publisher syllabus documents
on a daily cadence. ETag, Last-Modified, Content-Length and content type are retained
as check events. A changed fingerprint is surfaced at `GET /api/syllabus/source-updates`
and in the Syllabus page. Mirrored UPPSC documents are excluded from the official
publisher monitor. Header changes are evidence of a possible revision, not proof of
a syllabus change; the syllabus is never rewritten from headers alone.

The editorial hierarchy now includes additional PCS 2025 Mains GS I–VI subdivisions
and common 2025 PCS/ACF-RFO preliminary subdivisions. These are clearly labelled
editorial study subdivisions. They are not presented as verbatim official subclauses.
The 2026 PCS source and 2025 UPPSC source cycles remain distinct.

## Remaining source-verification boundaries

The repository still does not claim that every optional-subject paper for CSE, IFoS
and ACF/RFO has been transcribed into every atomic subtopic. In particular, specialist
optional syllabi must be imported from and checked against the applicable official
notification before being treated as complete. UPPSC's mirrored 2025 copy still needs
Commission-hosted confirmation. A 2028 syllabus is not assumed until the 2028 notice
is published and verified.
