"""Versioned, source-linked syllabus catalogue.

Only syllabus headings represented in the cited examination documents are seeded here.
The catalogue is cycle-specific; a past-cycle source is never silently promoted to 2028.
"""
from app import db as sqlite3
from datetime import datetime, timezone
import hashlib
import json

SOURCES = [
    {
        "source_id": "upsc-cse-2026-notice",
        "exam_id": "upsc_cse",
        "cycle_year": 2026,
        "title": "Civil Services Examination 2026 — Examination Notice No. 05/2026-CSE",
        "issuing_body": "Union Public Service Commission",
        "document_url": "https://www.upsc.gov.in/sites/default/files/Notif-CSP-2026-Engl-060226Rev.pdf",
        "landing_url": "https://www.upsc.gov.in/examinations/Civil%20Services%20%28Preliminary%29%20Examination%2C%202026",
        "publication_date": "2026-02-04",
        "source_kind": "official_notice",
        "verification_status": "official_publisher",
        "notes": "Official UPSC notice. Syllabus is in Appendix I, Section III. Use as a 2026 baseline only; refresh against the applicable 2028 notice before exam-specific scheduling.",
    },
    {
        "source_id": "upsc-ifos-2026-rules",
        "exam_id": "upsc_ifos",
        "cycle_year": 2026,
        "title": "Indian Forest Service Examination 2026 Rules",
        "issuing_body": "Ministry of Environment, Forest and Climate Change / Government of India",
        "document_url": "https://egazette.gov.in/WriteReadData/2026/269830.pdf",
        "landing_url": "https://egazette.gov.in/",
        "publication_date": "2026-02-04",
        "source_kind": "gazette_notification",
        "verification_status": "official_publisher",
        "notes": "Official Gazette of India notification. The IFoS preliminary stage uses the Civil Services Preliminary Examination. Main syllabus and optional subject rules are in the Gazette appendices. Refresh for 2028.",
    },
    {
        "source_id": "uppsc-combined-2025-notice",
        "exam_id": "uppsc_pcs",
        "cycle_year": 2025,
        "title": "UPPSC Combined State / Upper Subordinate Services and ACF/RFO Services Examination 2025 — Advertisement A-1/E-1/2025",
        "issuing_body": "Uttar Pradesh Public Service Commission",
        "document_url": "https://cdn-images.prepp.in/public/image/View_Enclosure_UPPSC_Notification_0117f86afb1e60c16a0cb18a0b7c74e3.pdf",
        "landing_url": "https://uppsc.up.nic.in/Home",
        "publication_date": "2025-02-20",
        "source_kind": "official_notification_copy_mirrored",
        "verification_status": "official_document_copy_mirrored",
        "notes": "The PDF text identifies UPPSC Advertisement A-1/E-1/2025. The accessible copy is hosted by a third-party mirror, not the Commission domain; treat it as a transcription/reference copy and confirm the same document on the UPPSC portal before relying on it for a live cycle.",
    },
    {
        "source_id": "uppsc-pcs-2026-notice",
        "exam_id": "uppsc_pcs",
        "cycle_year": 2026,
        "title": "UPPSC Combined State / Upper Subordinate Services (PCS) Examination 2026 — Advertisement A-1/E-1/2026",
        "issuing_body": "Uttar Pradesh Public Service Commission",
        "document_url": "https://sdsvm.in/wp-content/uploads/2026/11/uppsc-pcs-2026-notification-advt-a-1-e-1-2026.pdf",
        "landing_url": "https://uppsc.up.nic.in/",
        "publication_date": "2026-06-25",
        "source_kind": "official_notification_copy_mirrored",
        "verification_status": "official_document_copy_mirrored",
        "notes": "The PDF identifies UPPSC Advertisement A-1/E-1/2026 and includes Appendix 3 preliminary syllabus and Appendix 4 mains syllabus. UPPSC's official homepage independently lists a notice for A-1/E-1/2026, but the full PDF copy currently accessible for syllabus extraction is hosted by a third party, not uppsc.up.nic.in. Keep the full syllabus evidence mirrored/unverified until the Commission-hosted advertisement is located.",
    },
    {
        "source_id": "uppsc-acf-rfo-2025-appendices",
        "exam_id": "uppsc_acf_rfo",
        "cycle_year": 2025,
        "title": "UPPSC ACF/RFO Services Examination 2025 — Appendices 3, 5 and 6 of Advertisement A-1/E-1/2025",
        "issuing_body": "Uttar Pradesh Public Service Commission",
        "document_url": "https://cdn-images.prepp.in/public/image/View_Enclosure_UPPSC_Notification_ce87c8a0e4cc86ea56b1eec167db36b9.pdf",
        "landing_url": "https://uppsc.up.nic.in/Home",
        "publication_date": "2025-02-20",
        "source_kind": "official_notification_copy_mirrored",
        "verification_status": "official_document_copy_mirrored",
        "notes": "The accessible copy includes the common preliminary syllabus, ACF/RFO main scheme, optional subject list and optional subject syllabus. Verify the official UPPSC-hosted notice and the applicable recruitment rules before using for a live cycle.",
    },
]

# Each node is tied to one source and one paper/stage. Parent IDs express hierarchy.
NODES = [
    # CSE
    ("cse-pre", None, "preliminary", "GS-I", "General Studies Paper I", "Current events; Indian history and national movement; Indian and world geography; polity and governance; economic and social development; environment, biodiversity and climate change; general science.", 1, "paper"),
    ("cse-pre-current", "cse-pre", "preliminary", "GS-I", "Current events of national and international importance", "Current events of national and international importance.", 1, "topic"),
    ("cse-pre-history", "cse-pre", "preliminary", "GS-I", "History of India and Indian National Movement", "History of India and the Indian National Movement.", 2, "topic"),
    ("cse-pre-geography", "cse-pre", "preliminary", "GS-I", "Indian and World Geography", "Physical, social and economic geography of India and the world.", 3, "topic"),
    ("cse-pre-polity", "cse-pre", "preliminary", "GS-I", "Indian Polity and Governance", "Constitution, political system, Panchayati Raj, public policy and rights issues.", 4, "topic"),
    ("cse-pre-economy", "cse-pre", "preliminary", "GS-I", "Economic and Social Development", "Sustainable development, poverty, inclusion, demographics and social sector initiatives.", 5, "topic"),
    ("cse-pre-environment", "cse-pre", "preliminary", "GS-I", "Environment, Biodiversity and Climate Change", "General issues not requiring subject specialisation.", 6, "topic"),
    ("cse-pre-science", "cse-pre", "preliminary", "GS-I", "General Science", "General Science.", 7, "topic"),
    ("cse-csat", None, "preliminary", "GS-II", "General Studies Paper II (CSAT)", "Comprehension, interpersonal skills, logical reasoning, decision making, general mental ability, basic numeracy and data interpretation. Qualifying paper; minimum 33%.", 2, "paper"),
    ("cse-mains-essay", None, "mains", "P-I", "Essay", "Essay paper.", 1, "paper"),
    ("cse-mains-gs1", None, "mains", "GS-I", "Indian Heritage, History, Society and Geography", "Indian culture; modern and world history; Indian society; physical, world and Indian geography.", 2, "paper"),
    ("cse-mains-gs2", None, "mains", "GS-II", "Governance, Constitution, Polity, Social Justice and International Relations", "Constitution, governance, social justice and international relations.", 3, "paper"),
    ("cse-mains-gs3", None, "mains", "GS-III", "Technology, Economic Development, Biodiversity, Environment, Security and Disaster Management", "Economy, agriculture, science and technology, environment, disaster management and internal security.", 4, "paper"),
    ("cse-mains-gs4", None, "mains", "GS-IV", "Ethics, Integrity and Aptitude", "Ethics and human interface, attitude, aptitude, emotional intelligence, public service values, probity and case studies.", 5, "paper"),
    ("cse-mains-optional", None, "mains", "P-VI/VII", "Optional Subject Papers", "Two papers in one optional subject selected from the CSE notification's list; do not assume IFoS optionals apply.", 6, "paper"),
    ("cse-mains-language", None, "mains", "Qualifying", "Indian Language and English", "Qualifying language papers as specified in the applicable CSE notice.", 7, "paper"),
    ("cse-interview", None, "interview", "Personality Test", "Interview / Personality Test", "Personality assessment described in the CSE notice.", 8, "paper"),

    # IFoS
    ("ifos-pre-gs1", None, "preliminary", "CSE Prelims GS-I", "Civil Services Preliminary General Studies Paper I", "IFoS screening uses the Civil Services Preliminary Examination GS Paper I.", 1, "paper"),
    ("ifos-pre-gs2", None, "preliminary", "CSE Prelims GS-II", "Civil Services Preliminary General Studies Paper II (CSAT)", "Qualifying paper with the minimum qualifying marks specified in the IFoS rules.", 2, "paper"),
    ("ifos-main-english", None, "mains", "Paper I", "General English", "Compulsory General English paper, 300 marks in the 2026 rules.", 2, "paper"),
    ("ifos-main-gk", None, "mains", "Paper II", "General Knowledge", "Compulsory General Knowledge paper, 300 marks in the 2026 rules.", 3, "paper"),
    ("ifos-forestry", None, "mains", "Optional: Forestry", "Forestry (two papers)", "Optional subject with Paper I and Paper II. Includes silviculture, agroforestry, soils, watershed, forest management, protection, wildlife, economics and legislation.", 4, "optional"),
    ("ifos-forestry-silvi", "ifos-forestry", "mains", "Forestry Paper I", "Silviculture and silvicultural systems", "General silvicultural principles, regeneration, nursery and planting, tending, forest types and silvicultural systems.", 1, "topic"),
    ("ifos-forestry-agro", "ifos-forestry", "mains", "Forestry Paper I", "Agroforestry, social forestry and joint forest management", "Agroforestry, social/urban forestry, people's participation and joint forest management.", 2, "topic"),
    ("ifos-forestry-soils", "ifos-forestry", "mains", "Forestry Paper I", "Forest soils, soil conservation and watershed management", "Forest soil properties, erosion, soil conservation, watershed development and forest hydrology.", 3, "topic"),
    ("ifos-forestry-mgmt", "ifos-forestry", "mains", "Forestry Paper II", "Forest management and mensuration", "Forest management, working plans, inventory and mensuration.", 4, "topic"),
    ("ifos-forestry-protect", "ifos-forestry", "mains", "Forestry Paper II", "Forest protection and wildlife biology", "Forest injuries, pests, diseases, fire, grazing, wildlife impacts and protection.", 5, "topic"),
    ("ifos-forestry-law", "ifos-forestry", "mains", "Forestry Paper II", "Forest economics and legislation", "Forest economics, policies, Indian forest laws, conservation and wildlife legislation.", 6, "topic"),
    ("ifos-geology", None, "mains", "Optional: Geology", "Geology (two papers)", "Optional subject with Paper I and Paper II.", 5, "optional"),
    ("ifos-geology-general", "ifos-geology", "mains", "Geology Paper I", "General Geology", "Earth origin and interior, volcanism, earthquakes, plate tectonics and geologic processes.", 1, "topic"),
    ("ifos-geology-geomorph", "ifos-geology", "mains", "Geology Paper I", "Geomorphology and Remote Sensing", "Landforms, weathering, drainage, geomorphic cycles, remote sensing, GIS and GPS.", 2, "topic"),
    ("ifos-geology-structural", "ifos-geology", "mains", "Geology Paper I", "Structural Geology", "Geologic mapping, stress and strain, folds, faults, foliations and structural analysis.", 3, "topic"),
    ("ifos-geology-paleo", "ifos-geology", "mains", "Geology Paper I", "Paleontology", "Fossil preservation, microfossils, fossil groups and evolutionary trends.", 4, "topic"),
    ("ifos-geology-strat", "ifos-geology", "mains", "Geology Paper I", "Stratigraphy and Geology of India", "Stratigraphic classification, Indian geological sequences and Himalayan evolution.", 5, "topic"),
    ("ifos-geology-hydro", "ifos-geology", "mains", "Geology Paper I", "Hydrogeology and Engineering Geology", "Groundwater, aquifers, recharge, geological investigations, landslides and engineering properties of rocks.", 6, "topic"),
    ("ifos-geology-mineralogy", "ifos-geology", "mains", "Geology Paper II", "Mineralogy", "Crystal symmetry, crystallography, optical mineralogy and rock-forming minerals.", 1, "topic"),
    ("ifos-geology-petrology", "ifos-geology", "mains", "Geology Paper II", "Igneous and Metamorphic Petrology", "Magma generation, igneous petrology, metamorphic processes, facies and Indian granulite terrains.", 2, "topic"),
    ("ifos-geology-sedimentology", "ifos-geology", "mains", "Geology Paper II", "Sedimentology", "Sediment formation, diagenesis, sedimentary rocks, facies, provenance and Indian basins.", 3, "topic"),
    ("ifos-geology-economic", "ifos-geology", "mains", "Geology Paper II", "Economic Geology", "Ore deposits, Indian mineral resources, coal, petroleum, mineral policy and conservation.", 4, "topic"),
    ("ifos-geology-mining", "ifos-geology", "mains", "Geology Paper II", "Mining Geology", "Prospecting, exploration, sampling, reserve estimation, mining and beneficiation.", 5, "topic"),
    ("ifos-geology-geochemistry", "ifos-geology", "mains", "Geology Paper II", "Geochemistry and Environmental Geology", "Earth and planetary composition, crystal chemistry, thermodynamics, hazards, pollution and environmental legislation.", 6, "topic"),
    ("ifos-interview", None, "interview", "Personality Test", "Interview / Personality Test", "Personality test as prescribed in the IFoS rules.", 6, "paper"),

    # UPPSC PCS
    ("pcs-pre-gs1", None, "preliminary", "GS-I", "General Studies Paper I", "Current events, history, geography, polity, economy and social development, environment and general science.", 1, "paper"),
    ("pcs-pre-csat", None, "preliminary", "GS-II", "General Studies Paper II", "Comprehension, communication, reasoning, decision making, mental ability, elementary mathematics, General English and General Hindi at the prescribed level.", 2, "paper"),
    ("pcs-mains-hindi", None, "mains", "Paper I", "General Hindi", "Compulsory General Hindi paper.", 1, "paper"),
    ("pcs-mains-essay", None, "mains", "Paper II", "Essay", "Compulsory essay paper.", 2, "paper"),
    ("pcs-mains-gs1", None, "mains", "GS-I", "General Studies Paper I", "History, Indian national movement and culture, population, environment, urbanisation, geography, current events, agriculture, trade and Uttar Pradesh-specific knowledge.", 3, "paper"),
    ("pcs-mains-gs2", None, "mains", "GS-II", "General Studies Paper II", "Constitution, governance, social justice, international relations and related topics as specified in the notice.", 4, "paper"),
    ("pcs-mains-gs3", None, "mains", "GS-III", "General Studies Paper III", "Economy, agriculture, science and technology, environment, security and disaster-related themes as specified in the notice.", 5, "paper"),
    ("pcs-mains-gs4", None, "mains", "GS-IV", "General Studies Paper IV", "Ethics, integrity and aptitude as specified in the notice.", 6, "paper"),
    ("pcs-mains-gs5", None, "mains", "GS-V", "General Studies Paper V", "Uttar Pradesh history, culture, society, polity, governance, security, health, education and current affairs.", 7, "paper"),
    ("pcs-mains-gs6", None, "mains", "GS-VI", "General Studies Paper VI", "Uttar Pradesh economy, budget, agriculture, forestry, geography, natural resources, environment and infrastructure.", 8, "paper"),
    ("pcs-interview", None, "interview", "Personality Test", "Personality Test", "Personality test as specified in the applicable UPPSC notice.", 9, "paper"),

    # UPPSC PCS 2026 preliminary syllabus (Appendix 3, third-party copy of UPPSC advertisement)
    ("pcs26-pre-gs1", None, "preliminary", "GS-I", "General Studies Paper I", "Current events; Indian history and national movement; India and world geography; polity and governance; economic and social development; environment, biodiversity and climate change; general science, with special reference to Uttar Pradesh.", 1, "paper"),
    ("pcs26-pre-gs2", None, "preliminary", "GS-II", "General Studies Paper II", "Comprehension, interpersonal and communication skills, reasoning, decision making, general mental ability, elementary mathematics, General English and General Hindi up to Class X level.", 2, "paper"),

    # UPPSC ACF/RFO
    ("acf-pre-gs1", None, "preliminary", "GS-I", "Common Preliminary General Studies Paper I", "The 2025 UPPSC notice states the same Appendix-3 preliminary syllabus applies to PCS and ACF/RFO.", 1, "paper"),
    ("acf-pre-gs2", None, "preliminary", "GS-II", "Common Preliminary General Studies Paper II", "The 2025 UPPSC notice states the same Appendix-3 preliminary syllabus applies to PCS and ACF/RFO.", 2, "paper"),
    ("acf-main-hindi-essay", None, "mains", "Paper I", "General Hindi and Essay", "Compulsory paper in the 2025 ACF/RFO scheme.", 1, "paper"),
    ("acf-main-gs1", None, "mains", "Paper II", "General Studies Paper I", "Compulsory General Studies paper.", 2, "paper"),
    ("acf-main-gs2", None, "mains", "Paper III", "General Studies Paper II", "Compulsory General Studies paper.", 3, "paper"),
    ("acf-main-optional-subject-1", None, "mains", "Papers IV and V", "Optional Subject 1 (two papers)", "First optional subject selected from the 2025 ACF/RFO notification list.", 4, "optional"),
    ("acf-main-optional-subject-2", None, "mains", "Papers VI and VII", "Optional Subject 2 (two papers)", "Second optional subject selected from the 2025 ACF/RFO notification list.", 5, "optional"),
    
    ("acf-interview", None, "interview", "Personality Test", "Interview / Personality Test", "Personality test as specified in the applicable UPPSC ACF/RFO notice.", 7, "paper"),
]

# Explicit crosswalks only where the source documents state the same screening syllabus.
CROSSWALKS = [
    ("cse-pre", "ifos-pre-gs1", "same_screening_exam", "IFoS 2026 rules require candidates to qualify the Civil Services Preliminary Examination."),
    ("cse-csat", "ifos-pre-gs2", "same_screening_paper", "IFoS 2026 rules prescribe the CSE Preliminary GS Paper II as a qualifying paper."),
    ("pcs-pre-gs1", "acf-pre-gs1", "same_notice_appendix", "UPPSC 2025 Appendix 3 explicitly applies to both PCS and ACF/RFO."),
    ("pcs-pre-csat", "acf-pre-gs2", "same_notice_appendix", "UPPSC 2025 Appendix 3 explicitly applies to both PCS and ACF/RFO."),
]


def ensure_syllabus_schema(database_path: str) -> None:
    with sqlite3.connect(database_path) as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS syllabus_sources (
            source_id TEXT PRIMARY KEY,
            exam_id TEXT NOT NULL,
            cycle_year INTEGER NOT NULL,
            title TEXT NOT NULL,
            issuing_body TEXT NOT NULL,
            document_url TEXT NOT NULL,
            landing_url TEXT NOT NULL,
            publication_date TEXT,
            source_kind TEXT NOT NULL,
            verification_status TEXT NOT NULL,
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            UNIQUE(exam_id, cycle_year, title)
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS syllabus_nodes (
            node_id TEXT PRIMARY KEY,
            exam_id TEXT NOT NULL,
            source_id TEXT NOT NULL REFERENCES syllabus_sources(source_id),
            parent_node_id TEXT REFERENCES syllabus_nodes(node_id),
            stage TEXT NOT NULL,
            paper_code TEXT NOT NULL,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            sort_order INTEGER NOT NULL DEFAULT 0,
            node_type TEXT NOT NULL DEFAULT 'topic',
            UNIQUE(node_id, source_id)
        )""")
        columns = {row[1] for row in conn.execute("PRAGMA table_info(syllabus_nodes)")}
        if "source_locator" not in columns:
            conn.execute("ALTER TABLE syllabus_nodes ADD COLUMN source_locator TEXT NOT NULL DEFAULT ''")
        if "taxonomy_topic_id" not in columns:
            conn.execute("ALTER TABLE syllabus_nodes ADD COLUMN taxonomy_topic_id TEXT NOT NULL DEFAULT ''")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_syllabus_nodes_exam_stage ON syllabus_nodes(exam_id, stage, sort_order)")
        conn.execute("""CREATE TABLE IF NOT EXISTS syllabus_source_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_id TEXT NOT NULL REFERENCES syllabus_sources(source_id) ON DELETE CASCADE,
            version_number INTEGER NOT NULL,
            snapshot_kind TEXT NOT NULL DEFAULT 'catalogue_snapshot',
            content_hash TEXT NOT NULL,
            snapshot_json TEXT NOT NULL,
            captured_at TEXT NOT NULL,
            UNIQUE(source_id,version_number),
            UNIQUE(source_id,content_hash)
        )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_syllabus_source_versions ON syllabus_source_versions(source_id,version_number)")
        conn.execute("""CREATE TABLE IF NOT EXISTS syllabus_crosswalks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_node_id TEXT NOT NULL REFERENCES syllabus_nodes(node_id),
            target_node_id TEXT NOT NULL REFERENCES syllabus_nodes(node_id),
            relation TEXT NOT NULL,
            rationale TEXT NOT NULL,
            UNIQUE(source_node_id, target_node_id, relation)
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS optional_subject_catalog (
            exam_id TEXT NOT NULL, subject_code TEXT NOT NULL, subject_name TEXT NOT NULL,
            source_id TEXT NOT NULL REFERENCES syllabus_sources(source_id),
            PRIMARY KEY(exam_id, subject_code)
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS optional_subject_conflicts (
            exam_id TEXT NOT NULL, subject_a TEXT NOT NULL, subject_b TEXT NOT NULL, reason TEXT NOT NULL,
            PRIMARY KEY(exam_id, subject_a, subject_b)
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS candidate_optional_subjects (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            exam_id TEXT NOT NULL, subject_code TEXT NOT NULL, updated_at TEXT NOT NULL,
            PRIMARY KEY(user_id, exam_id, subject_code)
        )""")
        conn.commit()


def seed_syllabus_catalog(database_path: str) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(database_path) as conn:
        for source in SOURCES:
            conn.execute(
                """INSERT INTO syllabus_sources
                (source_id,exam_id,cycle_year,title,issuing_body,document_url,landing_url,publication_date,
                 source_kind,verification_status,notes,created_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(source_id) DO UPDATE SET
                  exam_id=excluded.exam_id,cycle_year=excluded.cycle_year,title=excluded.title,
                  issuing_body=excluded.issuing_body,document_url=excluded.document_url,
                  landing_url=excluded.landing_url,publication_date=excluded.publication_date,
                  source_kind=excluded.source_kind,verification_status=excluded.verification_status,
                  notes=excluded.notes""",
                (*[source[k] for k in ("source_id","exam_id","cycle_year","title","issuing_body","document_url","landing_url","publication_date","source_kind","verification_status","notes")], now),
            )
        source_for_exam = {s["exam_id"]: s["source_id"] for s in SOURCES}
        for node in NODES:
            node_id, parent, stage, paper, title, description, order, node_type = node
            exam_id = "upsc_cse" if node_id.startswith("cse-") else "upsc_ifos" if node_id.startswith("ifos-") else "uppsc_pcs" if node_id.startswith(("pcs-", "pcs26-")) else "uppsc_acf_rfo"
            source_id = source_for_exam[exam_id]
            if exam_id == "uppsc_pcs":
                source_id = "uppsc-pcs-2026-notice" if node_id.startswith("pcs26-") else "uppsc-combined-2025-notice"
            source_locator = (
                "Appendix I, Section III (CSE syllabus)" if exam_id == "upsc_cse"
                else "Gazette 2026, Appendix I, Section II/III (IFoS scheme and syllabus)" if exam_id == "upsc_ifos"
                else "Advertisement A-1/E-1/2026, Appendix 3 (PCS preliminary syllabus)" if node_id.startswith("pcs26-")
                else "Advertisement A-1/E-1/2025, Appendix 4 (PCS mains)" if exam_id == "uppsc_pcs" and stage == "mains"
                else "Advertisement A-1/E-1/2025, Appendix 3 (common prelims)" if exam_id == "uppsc_pcs"
                else "Advertisement A-1/E-1/2025, Appendix 5/6 (ACF/RFO scheme and syllabus)"
            )
            conn.execute(
                """INSERT INTO syllabus_nodes
                (node_id,exam_id,source_id,parent_node_id,stage,paper_code,title,description,sort_order,node_type,source_locator)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(node_id) DO UPDATE SET
                  exam_id=excluded.exam_id,source_id=excluded.source_id,parent_node_id=excluded.parent_node_id,
                  stage=excluded.stage,paper_code=excluded.paper_code,title=excluded.title,
                  description=excluded.description,sort_order=excluded.sort_order,
                  node_type=excluded.node_type,source_locator=excluded.source_locator""",
                (node_id, exam_id, source_id, parent, stage, paper, title, description, order, node_type, source_locator),
            )
        optional_subjects = {
            "upsc_cse": [
                ("agriculture", "Agriculture"), ("animal_husbandry", "Animal Husbandry and Veterinary Science"),
                ("anthropology", "Anthropology"), ("botany", "Botany"), ("chemistry", "Chemistry"),
                ("civil_engineering", "Civil Engineering"), ("commerce_accountancy", "Commerce and Accountancy"),
                ("economics", "Economics"), ("electrical_engineering", "Electrical Engineering"),
                ("geography", "Geography"), ("geology", "Geology"), ("history", "History"),
                ("law", "Law"), ("management", "Management"), ("mathematics", "Mathematics"),
                ("mechanical_engineering", "Mechanical Engineering"), ("medical_science", "Medical Science"),
                ("philosophy", "Philosophy"), ("physics", "Physics"),
                ("political_science_ir", "Political Science and International Relations"),
                ("psychology", "Psychology"), ("public_administration", "Public Administration"),
                ("sociology", "Sociology"), ("statistics", "Statistics"), ("zoology", "Zoology"),
                ("literature_assamese", "Assamese Literature"), ("literature_bengali", "Bengali Literature"),
                ("literature_bodo", "Bodo Literature"), ("literature_dogri", "Dogri Literature"),
                ("literature_gujarati", "Gujarati Literature"), ("literature_hindi", "Hindi Literature"),
                ("literature_kannada", "Kannada Literature"), ("literature_kashmiri", "Kashmiri Literature"),
                ("literature_konkani", "Konkani Literature"), ("literature_maithili", "Maithili Literature"),
                ("literature_malayalam", "Malayalam Literature"), ("literature_manipuri", "Manipuri Literature"),
                ("literature_marathi", "Marathi Literature"), ("literature_nepali", "Nepali Literature"),
                ("literature_odia", "Odia Literature"), ("literature_punjabi", "Punjabi Literature"),
                ("literature_sanskrit", "Sanskrit Literature"), ("literature_santhali", "Santhali Literature"),
                ("literature_sindhi", "Sindhi Literature"), ("literature_tamil", "Tamil Literature"),
                ("literature_telugu", "Telugu Literature"), ("literature_urdu", "Urdu Literature"),
                ("literature_english", "English Literature"),
            ],
            "upsc_ifos": [
                ("agriculture", "Agriculture"), ("agricultural_engineering", "Agricultural Engineering"),
                ("animal_husbandry", "Animal Husbandry and Veterinary Science"), ("botany", "Botany"),
                ("chemistry", "Chemistry"), ("chemical_engineering", "Chemical Engineering"),
                ("civil_engineering", "Civil Engineering"), ("forestry", "Forestry"),
                ("geology", "Geology"), ("mathematics", "Mathematics"),
                ("mechanical_engineering", "Mechanical Engineering"), ("physics", "Physics"),
                ("statistics", "Statistics"), ("zoology", "Zoology"),
            ],
            "uppsc_acf_rfo": [
                ("agriculture", "Agriculture"), ("agricultural_engineering", "Agricultural Engineering"),
                ("animal_husbandry", "Animal Husbandry and Veterinary Science"), ("botany", "Botany"),
                ("chemistry", "Chemistry"), ("chemical_engineering", "Chemical Engineering"),
                ("civil_engineering", "Civil Engineering"), ("forestry", "Forestry"),
                ("geology", "Geology"), ("mathematics", "Mathematics"),
                ("mechanical_engineering", "Mechanical Engineering"), ("physics", "Physics"),
                ("statistics", "Statistics"), ("zoology", "Zoology"),
                ("horticulture", "Horticulture"), ("environmental_science", "Environmental Science"),
            ],
        }
        conflict_pairs = [
            ("agriculture", "agricultural_engineering", "Prohibited combination in the examination rules."),
            ("agriculture", "animal_husbandry", "Prohibited combination in the examination rules."),
            ("agriculture", "forestry", "Prohibited combination in the examination rules."),
            ("chemistry", "chemical_engineering", "Prohibited combination in the examination rules."),
            ("mathematics", "statistics", "Prohibited combination in the examination rules."),
        ]
        engineering = ["agricultural_engineering", "chemical_engineering", "civil_engineering", "mechanical_engineering"]
        for exam_id, subjects in optional_subjects.items():
            source_id = source_for_exam[exam_id]
            for code, name in subjects:
                conn.execute("""INSERT INTO optional_subject_catalog VALUES (?,?,?,?)
                    ON CONFLICT(exam_id,subject_code) DO UPDATE SET
                    subject_name=excluded.subject_name,source_id=excluded.source_id""",
                    (exam_id, code, name, source_id))
            for a, b, reason in conflict_pairs:
                conn.execute("INSERT OR IGNORE INTO optional_subject_conflicts VALUES (?,?,?,?)", (exam_id, a, b, reason))
            for i, a in enumerate(engineering):
                for b in engineering[i+1:]:
                    conn.execute("INSERT OR IGNORE INTO optional_subject_conflicts VALUES (?,?,?,?)", (exam_id, a, b, "Only one engineering subject may be selected."))
        for left, right, relation, rationale in CROSSWALKS:
            conn.execute(
                "INSERT OR IGNORE INTO syllabus_crosswalks(source_node_id,target_node_id,relation,rationale) VALUES (?,?,?,?)",
                (left, right, relation, rationale),
            )
        conn.commit()


def snapshot_syllabus_catalog(database_path: str) -> dict:
    """Record an immutable snapshot of seeded syllabus source metadata and hierarchy."""
    now = datetime.now(timezone.utc).isoformat()
    created = 0
    source_count = 0
    with sqlite3.connect(database_path) as conn:
        source_count = int(conn.execute("SELECT COUNT(*) FROM syllabus_sources").fetchone()[0])
        for source in conn.execute("SELECT * FROM syllabus_sources ORDER BY source_id").fetchall():
            source_id = source["source_id"]
            source_data = dict(source)
            node_rows = conn.execute("""SELECT node_id,exam_id,parent_node_id,stage,paper_code,
                title,description,sort_order,node_type,source_locator,taxonomy_topic_id
                FROM syllabus_nodes WHERE source_id=? ORDER BY stage,paper_code,sort_order,node_id""",
                (source_id,)).fetchall()
            subject_rows = conn.execute("""SELECT exam_id,subject_code,subject_name
                FROM optional_subject_catalog WHERE source_id=? ORDER BY subject_code""",
                (source_id,)).fetchall()
            snapshot = {"source": source_data, "nodes": [dict(row) for row in node_rows],
                        "optional_subjects": [dict(row) for row in subject_rows]}
            snapshot_json = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, default=str)
            digest = hashlib.sha256(snapshot_json.encode("utf-8")).hexdigest()
            exists = conn.execute("SELECT 1 FROM syllabus_source_versions WHERE source_id=? AND content_hash=?",
                                  (source_id,digest)).fetchone()
            if not exists:
                version = int(conn.execute("SELECT COALESCE(MAX(version_number),0)+1 FROM syllabus_source_versions WHERE source_id=?",
                                           (source_id,)).fetchone()[0])
                conn.execute("""INSERT INTO syllabus_source_versions(
                    source_id,version_number,snapshot_kind,content_hash,snapshot_json,captured_at)
                    VALUES(?,?,'catalogue_snapshot',?,?,?) RETURNING source_id""",
                    (source_id,version,digest,snapshot_json,now))
                created += 1
        conn.commit()
    return {"sources_snapshotted": source_count, "new_versions": created}


def syllabus_coverage_report(database_path: str, target_year: int = 2028) -> dict:
    """Return an honest, cycle-aware audit of syllabus source and outline coverage.

    Node counts describe what is currently represented in PrepCompass. They are
    not percentages of an official syllabus: the catalogue does not yet contain
    a complete, independently verified topic-by-topic transcription.
    """
    exam_labels = {
        "upsc_cse": "UPSC Civil Services Examination",
        "upsc_ifos": "UPSC Indian Forest Service",
        "uppsc_pcs": "UPPSC Combined State / Upper Subordinate Services",
        "uppsc_acf_rfo": "UPPSC Assistant Conservator of Forest / Range Forest Officer",
    }
    with sqlite3.connect(database_path) as conn:
        conn.row_factory = sqlite3.Row
        sources = [dict(row) for row in conn.execute(
            """SELECT source_id, exam_id, cycle_year, title, issuing_body,
                      document_url, landing_url, publication_date, source_kind,
                      verification_status, notes
               FROM syllabus_sources ORDER BY exam_id, cycle_year DESC"""
        )]
        nodes = [dict(row) for row in conn.execute(
            """SELECT n.node_id, n.exam_id, n.source_id, n.stage, n.paper_code,
                      n.title, n.node_type, n.source_locator, n.taxonomy_topic_id, s.cycle_year,
                      s.verification_status
               FROM syllabus_nodes n JOIN syllabus_sources s ON s.source_id=n.source_id
               ORDER BY n.exam_id, s.cycle_year DESC, n.stage, n.paper_code, n.sort_order"""
        )]
    by_exam = {}
    for exam_id, exam_name in exam_labels.items():
        exam_sources = [source for source in sources if source["exam_id"] == exam_id]
        exam_nodes = [node for node in nodes if node["exam_id"] == exam_id]
        cycles = []
        for source in exam_sources:
            source_nodes = [node for node in exam_nodes if node["source_id"] == source["source_id"]]
            cycles.append({
                "cycle_year": source["cycle_year"],
                "source_id": source["source_id"],
                "source_title": source["title"],
                "source_kind": source["source_kind"],
                "verification_status": source["verification_status"],
                "document_url": source["document_url"],
                "landing_url": source["landing_url"],
                "node_count": len(source_nodes),
                "paper_count": len({(node["stage"], node["paper_code"]) for node in source_nodes}),
                "topic_node_count": sum(node["node_type"] == "topic" for node in source_nodes),
                "subtopic_node_count": sum(node["node_type"] == "subtopic" for node in source_nodes),
                "taxonomy_linked_node_count": sum(bool(node.get("taxonomy_topic_id")) for node in source_nodes),
                "optional_node_count": sum(node["node_type"] == "optional" for node in source_nodes),
                "notes": source["notes"],
            })
        paper_map = {}
        for node in exam_nodes:
            key = (node["source_id"], node["cycle_year"], node["stage"], node["paper_code"])
            paper_map.setdefault(key, {
                "source_id": node["source_id"], "cycle_year": node["cycle_year"],
                "stage": node["stage"], "paper_code": node["paper_code"],
                "source_verification_status": node["verification_status"],
                "node_count": 0, "topic_node_count": 0, "subtopic_node_count": 0, "titles": [],
            })
            paper_map[key]["node_count"] += 1
            paper_map[key]["topic_node_count"] += int(node["node_type"] == "topic")
            paper_map[key]["subtopic_node_count"] += int(node["node_type"] == "subtopic")
            paper_map[key]["titles"].append(node["title"])
        has_target_source = any(source["cycle_year"] == target_year for source in exam_sources)
        by_exam[exam_id] = {
            "exam_name": exam_name,
            "target_year": target_year,
            "target_cycle_source_available": has_target_source,
            "target_cycle_status": "source_registered" if has_target_source else "not_yet_registered",
            "catalogue_status": "baseline_incomplete",
            "source_count": len(exam_sources),
            "node_count": len(exam_nodes),
            "paper_count": len({(node["source_id"], node["stage"], node["paper_code"]) for node in exam_nodes}),
            "topic_node_count": sum(node["node_type"] == "topic" for node in exam_nodes),
            "subtopic_node_count": sum(node["node_type"] == "subtopic" for node in exam_nodes),
            "taxonomy_linked_node_count": sum(bool(node.get("taxonomy_topic_id")) for node in exam_nodes),
            "cycles": cycles,
            "papers": list(paper_map.values()),
            "limitations": [
                "Node and paper counts are inventory counts, not syllabus-completion percentages.",
                "A source from an earlier cycle is not automatically valid for the target year.",
                "UPPSC source copies mirrored outside the Commission domain require confirmation against the official portal.",
                "The catalogue currently represents an outline; missing subtopics and optional-paper detail must not be assumed complete.",
            ],
        }
    return {
        "target_year": target_year,
        "overall_status": "baseline_incomplete",
        "exams": by_exam,
        "notice": "This report audits registered sources and represented outline nodes. It does not claim full syllabus coverage or certify that a prior-cycle syllabus applies to the target year.",
    }
