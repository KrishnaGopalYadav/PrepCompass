"""PDF ingestion and provenance-preserving PYQ extraction helpers.

Extraction is intentionally heuristic: every candidate remains pending human review.
"""
import hashlib
import json
import re
from app import db as sqlite3
from pathlib import Path
from typing import Any

from pypdf import PdfReader
try:
    import fitz
    import pytesseract
    from PIL import Image
    import io
    try:
        pytesseract.get_tesseract_version()
        OCR_AVAILABLE = True
    except Exception:
        OCR_AVAILABLE = False
except ImportError:
    OCR_AVAILABLE = False

MAX_PDF_BYTES = 15 * 1024 * 1024
STORAGE_ROOT = Path(__import__("os").getenv("PREPCOMPASS_DOCUMENTS_PATH", "/app/data/documents"))
EXAM_IDS = {"upsc_cse", "upsc_ifos", "uppsc_pcs", "uppsc_acf_rfo"}
STAGES = {"preliminary", "mains", "interview", "preliminary_and_mains"}


def ensure_document_pipeline_schema(database_path: str) -> None:
    with sqlite3.connect(database_path) as db:
        doc_columns = {r[1] for r in db.execute("PRAGMA table_info(resource_documents)")}
        additions = {
            "storage_path": "TEXT", "document_hash": "TEXT", "extraction_status": "TEXT NOT NULL DEFAULT 'not_started'",
            "page_count": "INTEGER", "created_by_user_id": "INTEGER",
        }
        for name, declaration in additions.items():
            if name not in doc_columns:
                db.execute(f"ALTER TABLE resource_documents ADD COLUMN {name} {declaration}")
        q_columns = {r[1] for r in db.execute("PRAGMA table_info(pyq_questions)")}
        for name, declaration in {
            "page_number": "INTEGER", "extraction_confidence": "REAL",
            "source_excerpt": "TEXT", "review_source": "TEXT",
            "subject": "TEXT NOT NULL DEFAULT 'Unclassified'",
            "classification_confidence": "REAL",
            "classification_status": "TEXT NOT NULL DEFAULT 'unclassified'",
            "classification_context_json": "TEXT NOT NULL DEFAULT '{}'",
        }.items():
            if name not in q_columns:
                db.execute(f"ALTER TABLE pyq_questions ADD COLUMN {name} {declaration}")
        db.execute("""CREATE TABLE IF NOT EXISTS document_pages (
            id INTEGER PRIMARY KEY AUTOINCREMENT, document_id INTEGER NOT NULL REFERENCES resource_documents(id) ON DELETE CASCADE,
            page_number INTEGER NOT NULL, text_content TEXT NOT NULL DEFAULT '', text_hash TEXT NOT NULL,
            extraction_method TEXT NOT NULL, char_count INTEGER NOT NULL, UNIQUE(document_id,page_number))""")
        db.execute("""CREATE TABLE IF NOT EXISTS answer_key_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT, document_id INTEGER NOT NULL REFERENCES resource_documents(id) ON DELETE CASCADE,
            version_number INTEGER NOT NULL, status TEXT NOT NULL, source_url TEXT NOT NULL, publisher TEXT NOT NULL,
            answers_json TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL,
            created_by_user_id INTEGER, UNIQUE(document_id,version_number))""")
        db.execute("""CREATE TABLE IF NOT EXISTS pyq_document_reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            document_id INTEGER NOT NULL REFERENCES resource_documents(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            checklist_json TEXT NOT NULL,
            reviewer_note TEXT NOT NULL,
            reviewed_at TEXT NOT NULL
        )""")
        db.execute("CREATE INDEX IF NOT EXISTS idx_pyq_document_reviews_doc ON pyq_document_reviews(document_id,reviewed_at)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_document_pages_doc ON document_pages(document_id,page_number)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_answer_key_doc ON answer_key_versions(document_id,version_number)")
        db.commit()


def validate_topic_ids(topic_ids: list[str]) -> list[str]:
    if len(topic_ids) > 20 or len(set(topic_ids)) != len(topic_ids):
        raise ValueError("Topic IDs must be unique and contain at most 20 entries")
    known = set()
    taxonomy = Path(__file__).resolve().parents[2] / "data" / "catalogs" / "gs_topic_taxonomy.json"
    if taxonomy.exists():
        payload = json.loads(taxonomy.read_text(encoding="utf-8"))
        known = {domain["id"] for domain in payload.get("domains", [])}
        known.update(f'{domain["id"]}.{sub[0]}' for domain in payload.get("domains", []) for sub in domain.get("subtopics", []))
    if known and any(item not in known for item in topic_ids):
        raise ValueError("One or more topic IDs are not present in the current GS taxonomy")
    if not known and any(not re.fullmatch(r"[a-z][a-z0-9_.-]{1,100}", item) for item in topic_ids):
        raise ValueError("Invalid topic ID")
    return topic_ids



def suggest_topic_ids(question_text: str, limit: int = 5, exam_id: str | None = None) -> list[dict]:
    """Return transparent keyword-based taxonomy hints; never auto-assign or approve."""
    text = re.sub(r"[^a-z0-9 ]", " ", question_text.lower())
    rules = [
        (["constitution", "fundamental rights", "directive principles", "article", "amendment", "preamble"], "gs.polity_governance.constitution", "Constitutional framework"),
        (["parliament", "lok sabha", "rajya sabha", "legislature", "bill", "speaker"], "gs.polity_governance.parliament", "Parliament and state legislatures"),
        (["federal", "centre state", "inter state", "governor", "union list"], "gs.polity_governance.federalism", "Federalism and Centre-State relations"),
        (["supreme court", "high court", "judicial review", "writ", "tribunal"], "gs.polity_governance.executive_judiciary", "Executive and judiciary"),
        (["panchayat", "municipality", "local body", "decentralisation"], "gs.polity_governance.local_government", "Local government and decentralisation"),
        (["budget", "fiscal deficit", "taxation", "gst", "public finance", "appropriation"], "gs.economy.public_finance", "Budget, taxation and public finance"),
        (["repo rate", "monetary policy", "rbi", "inflation", "banking", "npa"], "gs.economy.banking", "Banking and monetary policy"),
        (["gdp", "national income", "economic growth", "unemployment", "poverty", "inequality"], "gs.economy.macro", "Macroeconomy and national income"),
        (["crop", "irrigation", "minimum support price", "food security", "agriculture"], "gs.economy.agriculture", "Agriculture and food security"),
        (["biodiversity", "national park", "wildlife", "species", "biosphere", "ecosystem"], "gs.environment.biodiversity", "Biodiversity and protected areas"),
        (["climate change", "greenhouse", "carbon", "cop ", "paris agreement", "global warming"], "gs.environment.climate", "Climate change and international agreements"),
        (["pollution", "plastic waste", "solid waste", "air quality", "water pollution"], "gs.environment.pollution", "Pollution and waste management"),
        (["forest policy", "forest cover", "forest conservation", "forest rights", "protected forest"], "gs.environment.forests", "Forest policy and conservation"),
        (["monsoon", "river", "plateau", "mountain", "latitude", "longitude", "earthquake"], "gs.geography.physical_geography", "Physical geography"),
        (["ganga", "yamuna", "himalaya", "indian geography", "soil type"], "gs.geography.indian_geography", "Indian geography"),
        (["freedom struggle", "independence", "mughal", "gupta", "harappa", "indus valley"], "gs.history_culture.modern_india", "History and Culture"),
        (["health", "nutrition", "education", "demographic", "population", "vulnerable group"], "gs.social_justice.health", "Social justice and human development"),
        (["united nations", "bilateral", "foreign policy", "g20", "brics", "international relations"], "gs.international_relations.global_governance", "International Relations"),
        (["artificial intelligence", "semiconductor", "biotechnology", "space mission", "quantum", "digital public"], "gs.science_technology.emerging", "Science and Technology"),
        (["cyber security", "terrorism", "border management", "disaster management", "ndrf"], "gs.security_disaster.internal_security", "Internal Security and Disaster Management"),
        (["ethics", "integrity", "probity", "emotional intelligence", "aptitude", "public service values"], "gs.ethics.ethics_foundations", "Ethics, Integrity and Aptitude"),
        (["uttar pradesh", "up government", "up budget", "up agriculture", "lucknow", "prayagraj"], "up.state_specific.up_current", "Uttar Pradesh State Studies"),
    ]
    if exam_id in {"upsc_ifos", "uppsc_acf_rfo"}:
        rules.extend([
            (["forest", "silviculture", "working plan", "forest management", "mensuration", "agroforestry"], "ifos.forestry", "Forestry specialist"),
            (["solar system", "meteorite", "meteorites", "earth origin", "earth interior", "radioactivity", "age of earth"], "ifos.geology.earth_origin", "Earth origin and early geological history"),
            (["volcano", "volcanic", "eruption", "lava", "magma"], "ifos.geology.volcanology", "Volcanology and volcanic belts"),
            (["earthquake", "seismicity", "seismograph", "magnitude", "intensity scale"], "ifos.geology.seismology", "Earthquakes and seismicity"),
            (["plate tectonic", "continental drift", "sea floor spreading", "island arc", "deep sea trench", "mid ocean ridge", "isostasy", "orogeny"], "ifos.geology.plate_tectonics", "Plate tectonics and global geodynamics"),
            (["weathering", "mass wasting", "slope failure"], "ifos.geology.weathering_mass_wasting", "Weathering and mass wasting"),
            (["landform", "drainage pattern", "slope morphology"], "ifos.geology.landforms_drainage", "Landforms, slopes and drainage"),
            (["remote sensing", "aerial photograph", "electromagnetic spectrum", "satellite sensor", "geographic information system", "gps"], "ifos.geology.remote_sensing_gis", "Remote sensing, GIS and GPS in geology"),
            (["geological map", "map reading", "projection diagram", "geologic mapping"], "ifos.geology.geologic_mapping", "Geological maps and projection diagrams"),
            (["stress strain", "strain ellipsoid", "strain marker", "deformation"], "ifos.geology.stress_strain", "Stress, strain and rock deformation"),
            (["fold", "fault", "foliation", "lineation", "unconformity", "petrofabric"], "ifos.geology.folds_faults", "Folds, faults and structural fabrics"),
            (["microfossil", "foraminifera", "conodont", "palynology", "palaeoclimate", "paleoceanographic"], "ifos.geology.microfossils", "Microfossils and their applications"),
            (["trilobite", "brachiopod", "ammonoid", "cephalopod", "echinoid", "anthozoa"], "ifos.geology.fossil_groups", "Important invertebrate fossil groups"),
            (["siwalik", "gondwana flora", "hominidae", "equidae", "proboscidea"], "ifos.geology.gondwana_siwalik", "Siwalik fauna and Gondwana flora"),
            (["lithostratigraphy", "biostratigraphy", "chronostratigraphy", "magnetostratigraphy"], "ifos.geology.stratigraphic_classification", "Stratigraphic classification"),
            (["precambrian", "dharwar", "aravalli", "bundelkhand craton"], "ifos.geology.precambrian_india", "Precambrian geology of India"),
            (["phanerozoic", "cretaceous", "deccan trap", "permian", "triassic", "jurassic"], "ifos.geology.phanerozoic_india", "Phanerozoic geology of India"),
            (["himalaya", "indian tectonic", "palaeogeography", "paleogeography"], "ifos.geology.indian_tectonics_himalaya", "Indian tectonic framework and Himalayan evolution"),
            (["aquifer", "porosity", "permeability", "transmissivity", "hydraulic conductivity", "storage coefficient"], "ifos.geology.groundwater_aquifers", "Groundwater, aquifers and hydraulic properties"),
            (["groundwater recharge", "groundwater exploration", "salt water intrusion", "rainwater harvesting", "groundwater chemistry"], "ifos.geology.groundwater_exploration_management", "Groundwater exploration and management"),
            (["crystal system", "crystal symmetry", "x ray crystallography", "crystal defect"], "ifos.geology.crystal_systems_xray", "Crystal systems, symmetry and X-ray crystallography"),
            (["pleochroism", "birefringence", "extinction angle", "petrological microscope", "optical mineral"], "ifos.geology.optical_mineralogy", "Optical mineralogy"),
            (["silicate", "feldspar", "pyroxene", "amphibole", "olivine", "carbonate mineral", "sulphide mineral"], "ifos.geology.silicate_minerals", "Silicate and common rock-forming minerals"),
            (["magmatic differentiation", "magma generation", "assimilation", "reaction principle", "phase diagram"], "ifos.geology.magma_generation_differentiation", "Magma generation and differentiation"),
            (["igneous petrology", "granite", "syenite", "diorite", "charnockite", "anorthosite", "carbonatite", "deccan volcanic"], "ifos.geology.igneous_petrography", "Igneous petrography and petrogenesis"),
            (["metamorphic facies", "metamorphism", "metasomatism", "migmatite", "retrograde metamorphism", "granulite"], "ifos.geology.metamorphic_facies", "Metamorphic petrology and facies"),
            (["sedimentology", "diagenesis", "lithification", "sedimentary structure"], "ifos.geology.sediment_processes", "Sediment formation and diagenesis"),
            (["sedimentary facies", "provenance", "heavy mineral", "depositional environment"], "ifos.geology.facies_provenance", "Sedimentary facies, provenance and structures"),
            (["ore deposit", "gangue", "tenor of ore", "metallogenic", "ore localisation", "mineralisation"], "ifos.geology.ore_deposit_genesis", "Ore deposits and mineralisation processes"),
            (["iron ore", "bauxite", "chromium", "copper deposit", "uranium deposit", "manganese deposit", "titanium deposit"], "ifos.geology.indian_mineral_deposits", "Important Indian mineral deposits"),
            (["coal deposit", "petroleum basin", "hydrocarbon", "coal geology"], "ifos.geology.coal_petroleum", "Coal and petroleum geology"),
            (["mineral policy", "law of sea", "marine mineral", "mineral conservation"], "ifos.geology.mineral_policy_conservation", "Mineral policy and resource conservation"),
            (["geophysical prospecting", "geochemical prospecting", "geobotanical", "geological prospecting"], "ifos.geology.geological_prospecting", "Mineral prospecting and exploration methods"),
            (["sampling", "ore reserve", "reserve estimation", "grade estimation"], "ifos.geology.sampling_reserve_estimation", "Sampling and reserve estimation"),
            (["mineral beneficiation", "ore dressing", "mining method", "mineral processing"], "ifos.geology.mining_beneficiation", "Mining methods and beneficiation"),
            (["cosmic abundance", "planetary composition", "meteorite composition", "trace element"], "ifos.geology.cosmochemistry_earth_composition", "Cosmochemistry and Earth composition"),
            (["coordination number", "isomorphism", "polymorphism", "chemical bond", "thermodynamics"], "ifos.geology.crystal_chemistry_thermodynamics", "Crystal chemistry and thermodynamics"),
            (["coastal erosion", "mine waste", "fly ash", "radioactive waste", "environmental impact of mining"], "ifos.geology.environmental_hazards", "Natural hazards and mitigation"),
            (["marine pollution", "groundwater pollution", "surface water pollution", "environment protection legislation"], "ifos.geology.pollution_legislation", "Environmental pollution and legislation"),
            (["geology", "mineral", "stratigraphy", "palaeontology", "fossil", "tectonic"], "ifos.geology.general_geology", "General geology and geodynamics"),
        ])
    else:
        rules.extend([
            (["forest", "wildlife", "protected area", "forest ecosystem"], "gs.environment.forests", "Forest policy and conservation"),
        ])
    suggestions = []
    for keywords, topic_id, label in rules:
        hits = [word for word in keywords if word in text]
        if hits:
            suggestions.append({"topic_id": topic_id, "label": label, "matched_terms": hits,
                                "confidence": round(min(0.9, 0.45 + 0.1 * len(hits)), 2)})
    return sorted(suggestions, key=lambda x: x["confidence"], reverse=True)[:limit]




def classify_question(question_text: str, exam_id: str | None = None, *,
                      stage: str | None = None, paper_code: str | None = None,
                      cycle_year: int | None = None) -> dict:
    """Combine question text with available paper context; retain review provenance.

    A high score means a strong *suggestion*, never an approved or verified tag.
    Missing paper context is explicitly represented rather than guessed.
    """
    suggestions = suggest_topic_ids(question_text, limit=8, exam_id=exam_id)
    code = re.sub(r"[^A-Z0-9]+", "-", (paper_code or "").upper()).strip("-")
    code = re.sub(r"^GS-?(\\d+)$", r"GS-\\1", code)
    normalized_stage = {"prelims": "preliminary", "pre": "preliminary", "main": "mains"}.get(
        (stage or "").strip().lower(), (stage or "").strip().lower() or None
    )
    subject_hint = None
    if code.startswith(("GEOLOGY", "GEO-")):
        subject_hint = "Geology"
    elif code.startswith("FORESTRY"):
        subject_hint = "Forestry"
    elif code.startswith(("AGRICULTURE", "AGRI-")):
        subject_hint = "Agriculture"
    elif code.startswith(("BOTANY", "ZOOLOGY", "CHEMISTRY", "PHYSICS", "MATHEMATICS", "STATISTICS")):
        subject_hint = code.split("-")[0].title()

    if subject_hint == "Geology":
        suggestions = [item for item in suggestions if item["topic_id"].startswith("ifos.geology.")]
    elif subject_hint == "Forestry":
        suggestions = [item for item in suggestions if item["topic_id"].startswith("ifos.forestry.")]
    elif code.startswith(("GS-", "GENERAL-")) or normalized_stage == "preliminary":
        suggestions = [item for item in suggestions
                       if not item["topic_id"].startswith(("ifos.geology.", "ifos.forestry."))]

    for item in suggestions:
        context_match = bool(subject_hint and subject_for_topic(item["topic_id"]).lower() == subject_hint.lower())
        item["context_match"] = context_match
        item["confidence"] = round(min(0.98, item["confidence"] + (0.08 if context_match else 0.0)), 2)

    suggestions.sort(key=lambda item: (item["confidence"], item["context_match"]), reverse=True)
    confidence = suggestions[0]["confidence"] if suggestions else 0.0
    status = ("auto_mapped_pending_review" if confidence >= 0.70 else
              "suggested_pending_review" if suggestions else "unmapped")
    subject = subject_hint or (subject_for_topic(suggestions[0]["topic_id"]) if suggestions else "Unclassified")
    return {
        "exam_id": exam_id, "cycle_year": cycle_year, "stage": normalized_stage,
        "paper_code": code or None, "subject": subject,
        "topic_ids": [item["topic_id"] for item in suggestions[:5]],
        "suggestions": suggestions[:5], "confidence": confidence,
        "mapping_status": status,
        "review_required": True,
        "context_dimensions": [name for name, value in (
            ("exam_id", exam_id), ("cycle_year", cycle_year), ("stage", normalized_stage), ("paper_code", code)
        ) if value is not None],
    }


def subject_for_topic(topic_id: str) -> str:
    """Map stable taxonomy roots to readable subject labels."""
    root = ".".join(topic_id.split(".")[:2]) if topic_id.startswith(("gs.", "ifos.")) else topic_id
    return {
        "gs.history_culture": "History and Culture",
        "gs.geography": "Geography",
        "gs.polity_governance": "Polity and Governance",
        "gs.economy": "Economy",
        "gs.social_justice": "Social Justice",
        "gs.international_relations": "International Relations",
        "gs.science_technology": "Science and Technology",
        "gs.environment": "Environment and Ecology",
        "gs.security_disaster": "Internal Security and Disaster Management",
        "gs.ethics": "Ethics and Integrity",
        "ifos.forestry": "Forestry",
        "ifos.geology": "Geology",
        "up.state_specific": "Uttar Pradesh Specific Studies",
    }.get(root, "Unclassified")



def _question_candidates(text: str) -> list[dict[str, Any]]:
    # Deliberately conservative: numbered blocks only; all output is unverified.
    matches = list(re.finditer(r"(?m)^\s*(\d{1,3})[.)]\s+", text))
    output = []
    for index, match in enumerate(matches):
        block = text[match.end():matches[index + 1].start() if index + 1 < len(matches) else len(text)].strip()
        if len(block) < 25:
            continue
        option_matches = list(re.finditer(r"(?m)^\s*(?:\(([A-D])\)|([A-D])[.)])\s*(.+)$", block))
        options = []
        for option in option_matches:
            label = option.group(1) or option.group(2)
            options.append(f"{label}. {option.group(3).strip()}")
        if len(options) >= 2:
            question_text = block[:option_matches[0].start()].strip()
            qtype = "mcq"
        else:
            question_text, qtype = block, "written"
        question_text = re.sub(r"\s+", " ", question_text).strip()
        if len(question_text) < 20:
            continue
        output.append({"question_number": match.group(1), "question_text": question_text[:12000],
                       "options": options[:12], "question_type": qtype,
                       "confidence": round(min(0.95, 0.45 + len(options) * 0.08), 2)})
    return output


def ingest_pdf(database_path: str, document_id: int, user_id: int, filename: str, raw: bytes) -> dict:
    if len(raw) < 8 or len(raw) > MAX_PDF_BYTES:
        raise ValueError("PDF must be between 8 bytes and 15 MB")
    if not raw.startswith(b"%PDF-"):
        raise ValueError("Uploaded file is not a valid PDF")
    digest = hashlib.sha256(raw).hexdigest()
    STORAGE_ROOT.mkdir(parents=True, exist_ok=True)
    target = STORAGE_ROOT / f"{document_id}-{digest[:20]}.pdf"
    target.write_bytes(raw)
    try:
        reader = PdfReader(str(target), strict=False)
        if reader.is_encrypted:
            raise ValueError("Encrypted PDFs are not supported; upload an unlocked PDF")
        if len(reader.pages) > 500:
            raise ValueError("PDF exceeds the 500-page processing limit")
        pages = []
        for page_no, page in enumerate(reader.pages, start=1):
            extracted = (page.extract_text() or "").strip()
            method = "text" if extracted else "no_text"
            if len(extracted) < 80 and OCR_AVAILABLE:
                pdf_doc = fitz.open(str(target))
                pix = pdf_doc[page_no - 1].get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                image = Image.open(io.BytesIO(pix.tobytes("png")))
                ocr_text = pytesseract.image_to_string(image).strip()
                pdf_doc.close()
                if len(ocr_text) > len(extracted):
                    extracted = ocr_text
                    method = "ocr"
            pages.append((page_no, extracted, method))
    except Exception:
        target.unlink(missing_ok=True)
        raise
    candidates = []
    for page_no, page_text, method in pages:
        if page_text:
            for item in _question_candidates(page_text):
                item["page_number"] = page_no
                candidates.append(item)
    with sqlite3.connect(database_path) as db:
        existing = db.execute("SELECT document_hash,exam_id,cycle_year,stage,paper_code FROM resource_documents WHERE id=?", (document_id,)).fetchone()
        if not existing:
            target.unlink(missing_ok=True)
            raise LookupError("Paper record not found")
        if existing[0] and existing[0] != digest:
            target.unlink(missing_ok=True)
            raise ValueError("A different file is already attached to this paper record")
        db.execute("""UPDATE resource_documents SET storage_path=?,document_hash=?,mime_type='application/pdf',
            file_size=?,retrieved_at=CURRENT_TIMESTAMP,page_count=?,extraction_status=?,
            verification_status='file_attached',created_by_user_id=COALESCE(created_by_user_id,?) WHERE id=?""",
            (str(target), digest, len(raw), len(pages), "extracted" if candidates else ("needs_ocr" if pages and not OCR_AVAILABLE and not any(p[1] for p in pages) else "no_questions_detected"), user_id, document_id))
        for page_no, page_text, method in pages:
            db.execute("""INSERT OR REPLACE INTO document_pages(document_id,page_number,text_content,text_hash,extraction_method,char_count)
                VALUES(?,?,?,?,?,?)""", (document_id,page_no,page_text,hashlib.sha256(page_text.encode()).hexdigest(),method,len(page_text)))
        inserted = 0
        for item in candidates:
            try:
                classification = classify_question(
                    item["question_text"], exam_id=existing[1], cycle_year=existing[2],
                    stage=existing[3], paper_code=existing[4],
                )
                topic_ids = classification["topic_ids"]
                classification_confidence = classification["confidence"]
                subject = classification["subject"]
                # Preserve the persisted status vocabulary consumed by existing review screens.
                # The richer mapping_status remains available from classify_question().
                classification_status = "auto_suggested" if topic_ids else "unclassified"
                db.execute("""INSERT INTO pyq_questions(document_id,question_number,question_text,options_json,
                    question_type,answer_status,review_status,record_origin,created_at,page_number,
                    extraction_confidence,source_excerpt,review_source,topic_ids_json,tagging_status,
                    subject,classification_confidence,classification_status,classification_context_json)
                    VALUES(?,?,?,?,?,'not_available','pending_review','user_upload',CURRENT_TIMESTAMP,?,?,?,'pdf_extraction',?,?,?,?,?,?)""",
                    (document_id,item["question_number"],item["question_text"],json.dumps(item["options"]),
                     item["question_type"],item["page_number"],item["confidence"],item["question_text"][:500],
                     json.dumps(topic_ids), "suggested" if topic_ids else "untagged", subject,
                     classification_confidence, classification_status, json.dumps({
                         "exam_id": classification["exam_id"], "cycle_year": classification["cycle_year"],
                         "stage": classification["stage"], "paper_code": classification["paper_code"],
                         "mapping_status": classification["mapping_status"],
                         "context_dimensions": classification["context_dimensions"],
                         "review_required": classification["review_required"],
                     })))
                inserted += 1
            except sqlite3.IntegrityError:
                continue
        db.commit()
    return {"document_id":document_id,"sha256":digest,"page_count":len(pages),
            "questions_extracted":inserted,"extraction_status":"extracted" if candidates else ("needs_ocr" if pages and not OCR_AVAILABLE and not any(p[1] for p in pages) else "no_questions_detected"),
            "ocr_available":OCR_AVAILABLE,"notice":"Machine-extracted candidates are unverified and must be reviewed before use in PYQ mocks."}


def document_pages(database_path: str, document_id: int) -> list[dict]:
    with sqlite3.connect(database_path) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute(
            "SELECT page_number,extraction_method,char_count,text_hash,text_content FROM document_pages WHERE document_id=? ORDER BY page_number",
            (document_id,)).fetchall()]


def add_answer_key_version(database_path: str, document_id: int, user_id: int, status: str,
                           source_url: str, publisher: str, answers: dict, notes: str) -> int:
    if status not in {"provisional", "official", "corrected"}:
        raise ValueError("Invalid answer-key status")
    if not answers or len(answers) > 500:
        raise ValueError("Answer key must contain between 1 and 500 answers")
    if any(not str(k).strip() or len(str(k)) > 30 or not isinstance(v, (dict, list, str, int, float)) for k,v in answers.items()):
        raise ValueError("Invalid answer-key entry")
    with sqlite3.connect(database_path) as db:
        if not db.execute("SELECT 1 FROM resource_documents WHERE id=?", (document_id,)).fetchone():
            raise LookupError("Paper record not found")
        version = db.execute("SELECT COALESCE(MAX(version_number),0)+1 FROM answer_key_versions WHERE document_id=?", (document_id,)).fetchone()[0]
        cur = db.execute("""INSERT INTO answer_key_versions(document_id,version_number,status,source_url,publisher,
            answers_json,notes,created_at,created_by_user_id) VALUES(?,?,?,?,?,?,?,?,?)""",
            (document_id,version,status,source_url,publisher,json.dumps(answers,ensure_ascii=False),notes[:1000],
             __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),user_id))
        for number, answer in answers.items():
            if status in {"official","corrected"}:
                db.execute("""UPDATE pyq_questions SET answer_json=?,answer_status=? WHERE document_id=? AND question_number=?""",
                           (json.dumps(answer),status,document_id,str(number)))
            elif status == "provisional":
                db.execute("""UPDATE pyq_questions SET answer_json=?,answer_status='provisional' WHERE document_id=? AND question_number=?""",
                           (json.dumps(answer),document_id,str(number)))
        db.commit()
        return cur.lastrowid
