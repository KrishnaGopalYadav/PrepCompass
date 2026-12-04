# Version 1 base-material and automatic-classification milestone

## Product rule

Candidates choose their examinations, target years and study availability. PrepCompass owns the content operations: source discovery, metadata extraction, syllabus crosswalks, PYQ classification, topic-to-resource mapping and knowledge-index refresh. Manual tagging is not a student workflow.

## Seeded base catalogue

- 15 taxonomy domains and 148 topic learning paths.
- 58 curated official/educational source records.
- Each topic has learning objectives, a five-step study sequence, a study checklist, prelims and mains practice guidance, spaced-revision guidance and linked publisher resources.
- Coverage spans CSE, IFoS, UPPSC PCS and ACF/RFO, including specialist Forestry/Geology and Uttar Pradesh state-specific domains.
- Source links preserve the publisher as the authority. NCERT and IGNOU materials remain hosted by their publishers; copyright-protected files are not bundled or redistributed.

## Automatic classification

- Syllabus nodes are crosswalked to taxonomy IDs during API startup. Explicit syllabus expansion mappings are retained; unlinked nodes receive explainable phrase/token mappings and a confidence record.
- Official PDF discovery automatically creates paper metadata mappings when the official label/URL provides sufficient exam, year, stage and paper evidence. Ambiguous candidates remain visible but are not assigned invented metadata.
- Extracted questions receive deterministic fallback tags immediately and are then enriched by the configured free/local AI provider (Gemini free tier, Groq free tier or Ollama). Model-returned topic IDs are validated against the taxonomy and exam scope before persistence.
- AI classification does not approve OCR quality, paper completeness, answer keys or document storage rights. Those are separate provenance and quality checks.
- Existing pending extracted questions can be automatically classified when their paper is opened in the question-quality workspace or by the authenticated auto-classify endpoint.

## APIs

- GET /api/materials/catalog
- GET /api/materials/coverage
- GET /api/materials/topics/{topic_id}
- POST /api/resources/questions/auto-classify?document_id={id}

## Validation

- Backend tests cover catalogue population, exam filtering, topic-to-source links, automatic syllabus mapping and AI classification validation.
- Frontend build checks the new Study Materials workspace and notification-settings null guards.
