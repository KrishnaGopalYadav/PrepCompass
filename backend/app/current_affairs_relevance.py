"""Syllabus- and approved-PYQ-informed current-affairs relevance engine.

The baseline is deterministic and free to run. It combines:
- the versioned, source-linked syllabus catalogue;
- the shared GS taxonomy;
- vocabulary and topic frequencies from human-approved PYQs only;
- exam-specific stage/paper structure.

It never treats frequency as a prediction and never auto-approves a news item.
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from app import db as sqlite3

CLASSIFIER_VERSION = "syllabus-pyq-v2"
EXAMS = ("upsc_cse", "upsc_ifos", "uppsc_pcs", "uppsc_acf_rfo")
STOP_WORDS = {
    "about", "after", "against", "among", "also", "and", "are", "been", "being",
    "between", "both", "can", "could", "does", "during", "each", "from", "have",
    "having", "into", "its", "more", "most", "other", "over", "same", "such",
    "than", "that", "their", "them", "then", "there", "these", "they", "this",
    "those", "through", "under", "using", "was", "were", "what", "when", "where",
    "which", "while", "with", "within", "would", "will", "shall", "should",
    "india", "indian", "government", "ministry", "department", "official",
    "report", "reports", "released", "launches", "launched", "announced",
    "announces", "new", "scheme", "programme", "program", "initiative",
}
ALIASES = {
    "gs.environment.biodiversity": ("biodiversity", "species conservation", "protected area", "national park", "tiger reserve", "wildlife sanctuary", "biosphere reserve", "habitat conservation"),
    "gs.environment.ecology": ("ecosystem", "ecological", "ecology", "habitat", "food chain", "invasive species"),
    "gs.environment.climate": ("climate change", "greenhouse gas", "carbon emission", "carbon market", "climate finance", "global warming", "cop"),
    "gs.environment.pollution": ("air pollution", "water pollution", "plastic waste", "solid waste", "e waste", "waste management", "air quality"),
    "gs.environment.forests": ("forest cover", "forest conservation", "forest rights", "afforestation", "deforestation", "forest diversion", "joint forest management", "forest fire"),
    "gs.environment.wildlife": ("wildlife", "tiger", "elephant", "leopard", "human wildlife conflict", "wildlife corridor", "species recovery"),
    "gs.economy.banking": ("rbi", "repo rate", "monetary policy", "banking regulation", "non performing asset", "financial inclusion", "digital rupee"),
    "gs.economy.macro": ("gross domestic product", "gdp", "inflation", "economic growth", "national income", "unemployment", "fiscal deficit"),
    "gs.economy.public_finance": ("union budget", "state budget", "public expenditure", "tax revenue", "goods and services tax", "gst", "fiscal policy"),
    "gs.economy.agriculture": ("minimum support price", "food security", "crop insurance", "agricultural credit", "irrigation", "farmer producer organisation"),
    "gs.polity_governance.constitution": ("fundamental rights", "directive principles", "constitutional amendment", "supreme court", "article 21"),
    "gs.polity_governance.parliament": ("parliament", "lok sabha", "rajya sabha", "parliamentary committee", "legislative bill"),
    "gs.polity_governance.federalism": ("centre state relations", "inter state council", "finance commission", "governor", "federalism"),
    "gs.polity_governance.governance": ("e governance", "public service delivery", "social audit", "transparency", "accountability"),
    "gs.science_technology.digital": ("artificial intelligence", "machine learning", "digital public infrastructure", "cyber security", "data protection"),
    "gs.science_technology.space": ("space mission", "satellite", "launch vehicle", "isro", "remote sensing"),
    "gs.social_justice.health": ("public health", "healthcare", "nutrition", "immunisation", "epidemic"),
    "gs.social_justice.education": ("education policy", "higher education", "school education", "literacy"),
    "gs.international_relations.multilateral": ("united nations", "g20", "brics", "sco", "multilateral", "international treaty"),
    "gs.geography.indian_geography": ("ganga", "yamuna", "himalaya", "indian monsoon", "river basin", "groundwater"),
    "ifos.forestry.silviculture": ("silviculture", "forest regeneration", "nursery management", "plantation", "silvicultural system"),
    "ifos.forestry.forest_management": ("forest management", "working plan", "forest inventory", "forest mensuration", "sustainable forest management"),
    "ifos.forestry.forest_soils": ("forest soil", "watershed management", "soil conservation", "erosion control"),
    "ifos.forestry.agroforestry": ("agroforestry", "social forestry", "farm forestry", "joint forest management"),
    "ifos.forestry.forest_protection": ("forest fire", "forest pest", "forest disease", "forest protection", "illegal logging"),
    "ifos.forestry.wildlife_biology": ("wildlife biology", "wildlife management", "tiger", "elephant", "wildlife corridor", "human wildlife conflict"),
    "ifos.forestry.forest_law": ("forest legislation", "forest rights act", "wildlife protection act", "forest conservation act"),
    "ifos.geology.general_geology": ("plate tectonics", "earthquake", "volcanism", "geodynamics"),
    "ifos.geology.geomorphology": ("geomorphology", "remote sensing", "landform", "weathering"),
    "ifos.geology.hydrogeology": ("hydrogeology", "aquifer", "groundwater recharge", "groundwater"),
    "ifos.geology.earth_origin": ("origin of earth", "earth formation", "solar nebula", "meteorite"),
    "ifos.geology.volcanology": ("volcano", "volcanic eruption", "magma", "lava"),
    "ifos.geology.seismology": ("earthquake", "seismicity", "seismic waves", "earthquake magnitude"),
    "ifos.geology.plate_tectonics": ("plate tectonics", "continental drift", "sea floor spreading", "subduction zone"),
    "ifos.geology.remote_sensing_gis": ("remote sensing", "geographic information system", "gis", "satellite imagery"),
    "ifos.geology.geologic_mapping": ("geological map", "geologic mapping", "map interpretation"),
    "ifos.geology.stress_strain": ("rock deformation", "stress strain", "strain ellipsoid", "tectonic stress"),
    "ifos.geology.folds_faults": ("fold", "fault", "fault zone", "structural geology"),
    "ifos.geology.microfossils": ("microfossil", "foraminifera", "palynology", "conodont"),
    "ifos.geology.fossil_groups": ("trilobite", "brachiopod", "ammonoid", "fossil assemblage"),
    "ifos.geology.groundwater_aquifers": ("aquifer", "groundwater recharge", "groundwater exploration", "groundwater storage"),
    "ifos.geology.groundwater_exploration_management": ("groundwater management", "aquifer mapping", "groundwater conservation"),
    "ifos.geology.optical_mineralogy": ("optical mineralogy", "birefringence", "pleochroism", "polarising microscope"),
    "ifos.geology.silicate_minerals": ("silicate mineral", "feldspar", "pyroxene", "amphibole", "olivine"),
    "ifos.geology.magma_generation_differentiation": ("magma generation", "magmatic differentiation", "magma chamber"),
    "ifos.geology.igneous_petrography": ("igneous petrology", "granite", "basalt", "deccan traps", "carbonatite"),
    "ifos.geology.metamorphic_facies": ("metamorphic facies", "metamorphism", "granulite", "migmatite"),
    "ifos.geology.sediment_processes": ("sediment transport", "sediment deposition", "diagenesis", "sedimentology"),
    "ifos.geology.facies_provenance": ("sedimentary facies", "sediment provenance", "depositional environment"),
    "ifos.geology.ore_deposit_genesis": ("ore deposit", "mineralisation", "metallogenic", "ore genesis"),
    "ifos.geology.indian_mineral_deposits": ("iron ore deposit", "bauxite deposit", "copper deposit", "uranium deposit"),
    "ifos.geology.coal_petroleum": ("coal basin", "petroleum basin", "hydrocarbon exploration"),
    "ifos.geology.mineral_policy_conservation": ("mineral conservation", "critical minerals", "mineral policy", "marine minerals"),
    "ifos.geology.geological_prospecting": ("geochemical prospecting", "geophysical prospecting", "mineral exploration"),
    "ifos.geology.sampling_reserve_estimation": ("ore reserve estimation", "mineral sampling", "grade estimation"),
    "ifos.geology.mining_beneficiation": ("mineral beneficiation", "ore dressing", "mine tailings", "mining methods"),
    "ifos.geology.cosmochemistry_earth_composition": ("earth composition", "cosmic abundance", "meteorite composition"),
    "ifos.geology.crystal_chemistry_thermodynamics": ("crystal chemistry", "isomorphism", "polymorphism", "geochemical thermodynamics"),
    "ifos.geology.environmental_hazards": ("mine waste", "landslide hazard", "coastal erosion", "geological hazard"),
    "ifos.geology.pollution_legislation": ("groundwater pollution", "mine pollution", "radioactive waste", "environmental geology"),
    "up.state_specific.up_history": ("uttar pradesh history", "awadh", "bundelkhand history", "1857 uttar pradesh"),
    "up.state_specific.up_geography": ("uttar pradesh geography", "up river", "bundelkhand", "purvanchal"),
    "up.state_specific.up_agriculture": ("uttar pradesh agriculture", "up irrigation", "sugarcane", "western up agriculture"),
    "up.state_specific.up_schemes": ("uttar pradesh scheme", "up government scheme", "up cabinet", "uttar pradesh government"),
    "up.state_specific.up_environment": ("uttar pradesh forest", "up wildlife", "up wetland", "dudhwa", "national chambal sanctuary"),
    "up.state_specific.up_current": ("uttar pradesh", "up cabinet", "lucknow", "prayagraj", "varanasi", "gorakhpur", "bundelkhand"),
}
DOMAIN_NODES = {
    "upsc_cse": {
        "gs.history_culture": ("cse-pre-history", "cse-mains-gs1"),
        "gs.geography": ("cse-pre-geography", "cse-mains-gs1"),
        "gs.polity_governance": ("cse-pre-polity", "cse-mains-gs2"),
        "gs.economy": ("cse-pre-economy", "cse-mains-gs3"),
        "gs.social_justice": ("cse-mains-gs2",),
        "gs.international_relations": ("cse-mains-gs2",),
        "gs.science_technology": ("cse-pre-science", "cse-mains-gs3"),
        "gs.environment": ("cse-pre-environment", "cse-mains-gs3"),
        "gs.security_disaster": ("cse-mains-gs3",),
        "gs.ethics": ("cse-mains-gs4",),
    },
    "upsc_ifos": {
        "gs.history_culture": ("ifos-pre-gs1", "ifos-main-gk"),
        "gs.geography": ("ifos-pre-gs1", "ifos-main-gk"),
        "gs.polity_governance": ("ifos-pre-gs1", "ifos-main-gk"),
        "gs.economy": ("ifos-pre-gs1", "ifos-main-gk"),
        "gs.social_justice": ("ifos-pre-gs1", "ifos-main-gk"),
        "gs.international_relations": ("ifos-pre-gs1", "ifos-main-gk"),
        "gs.science_technology": ("ifos-pre-gs1", "ifos-main-gk"),
        "gs.environment": ("ifos-pre-gs1", "ifos-main-gk"),
        "gs.security_disaster": ("ifos-pre-gs1", "ifos-main-gk"),
        "ifos.forestry": ("ifos-forestry", "ifos-forestry-silvi", "ifos-forestry-agro", "ifos-forestry-soils", "ifos-forestry-mgmt", "ifos-forestry-protect", "ifos-forestry-law"),
        "ifos.geology": ("ifos-geology", "ifos-geology-general", "ifos-geology-geomorph", "ifos-geology-structural", "ifos-geology-paleo", "ifos-geology-strat", "ifos-geology-hydro",
                         "ifos-geology-mineralogy", "ifos-geology-petrology", "ifos-geology-sedimentology",
                         "ifos-geology-economic", "ifos-geology-mining", "ifos-geology-geochemistry"),
    },
    "uppsc_pcs": {
        "gs.history_culture": ("pcs-pre-gs1", "pcs26-pre-gs1", "pcs26-pre-history", "pcs-mains-gs1", "pcs-mains-gs5"),
        "gs.geography": ("pcs-pre-gs1", "pcs26-pre-gs1", "pcs26-pre-geography", "pcs-mains-gs1", "pcs-mains-gs6"),
        "gs.polity_governance": ("pcs-pre-gs1", "pcs26-pre-gs1", "pcs26-pre-polity", "pcs-mains-gs2", "pcs-mains-gs5"),
        "gs.economy": ("pcs-pre-gs1", "pcs26-pre-gs1", "pcs26-pre-economy", "pcs-mains-gs3", "pcs-mains-gs6"),
        "gs.social_justice": ("pcs-pre-gs1", "pcs-mains-gs2", "pcs-mains-gs5"),
        "gs.international_relations": ("pcs-mains-gs2",),
        "gs.science_technology": ("pcs-pre-gs1", "pcs26-pre-gs1", "pcs26-pre-science", "pcs-mains-gs3"),
        "gs.environment": ("pcs-pre-gs1", "pcs26-pre-gs1", "pcs26-pre-environment", "pcs-mains-gs1", "pcs-mains-gs3", "pcs-mains-gs6"),
        "gs.security_disaster": ("pcs-mains-gs2", "pcs-mains-gs3", "pcs-mains-gs5"),
        "gs.ethics": ("pcs-mains-gs4",),
        "up.state_specific": ("pcs-mains-gs5", "pcs-mains-gs6", "pcs-pre-gs1", "pcs26-pre-gs1"),
    },
    "uppsc_acf_rfo": {
        "gs.history_culture": ("acf-pre-gs1", "acf-main-gs1"),
        "gs.geography": ("acf-pre-gs1", "acf-main-gs1", "acf-main-gs2"),
        "gs.polity_governance": ("acf-pre-gs1", "acf-main-gs1", "acf-main-gs2"),
        "gs.economy": ("acf-pre-gs1", "acf-main-gs1", "acf-main-gs2"),
        "gs.social_justice": ("acf-pre-gs1", "acf-main-gs1", "acf-main-gs2"),
        "gs.international_relations": ("acf-pre-gs1", "acf-main-gs1"),
        "gs.science_technology": ("acf-pre-gs1", "acf-main-gs2"),
        "gs.environment": ("acf-pre-gs1", "acf-main-gs1", "acf-main-gs2"),
        "gs.security_disaster": ("acf-main-gs2",),
        "ifos.forestry": ("acf-main-optional-subject-1", "acf-main-optional-subject-2"),
        "ifos.geology": ("acf-main-optional-subject-1", "acf-main-optional-subject-2"),
        "up.state_specific": ("acf-pre-gs1", "acf-main-gs1", "acf-main-gs2"),
    },
}
EXAM_LABELS = {
    "upsc_cse": "UPSC Civil Services Examination",
    "upsc_ifos": "Indian Forest Service Examination",
    "uppsc_pcs": "UPPSC Combined State / Upper Subordinate Services",
    "uppsc_acf_rfo": "UPPSC Assistant Conservator of Forest / Range Forest Officer",
}


def _tokens(value: str) -> list[str]:
    return [word for word in re.findall(r"[a-z]{3,}", (value or "").lower()) if word not in STOP_WORDS]


def _taxonomy() -> list[dict]:
    path = Path(__file__).resolve().parents[2] / "data" / "catalogs" / "gs_topic_taxonomy.json"
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    topics = []
    for domain in payload.get("domains", []):
        domain_id = domain.get("id", "")
        domain_name = domain.get("name", "")
        for subtopic in domain.get("subtopics", []):
            if len(subtopic) >= 2:
                topics.append({
                    "topic_id": f"{domain_id}.{subtopic[0]}",
                    "domain_id": domain_id,
                    "domain_name": domain_name,
                    "label": str(subtopic[1]),
                })
    return topics


def _load_syllabus_nodes(database_path: str) -> dict[str, dict]:
    try:
        with sqlite3.connect(database_path) as db:
            db.row_factory = sqlite3.Row
            columns = {row[1] for row in db.execute("PRAGMA table_info(syllabus_nodes)")}
            taxonomy_column = "n.taxonomy_topic_id" if "taxonomy_topic_id" in columns else "'' AS taxonomy_topic_id"
            rows = db.execute(f"""SELECT n.node_id,n.exam_id,n.source_id,n.stage,n.paper_code,n.title,n.description,n.source_locator,
                {taxonomy_column},
                s.title source_title,s.document_url source_document_url,s.verification_status source_verification_status,s.cycle_year source_cycle_year
                FROM syllabus_nodes n LEFT JOIN syllabus_sources s ON s.source_id=n.source_id
                ORDER BY n.exam_id,n.stage,n.sort_order""").fetchall()
        return {row["node_id"]: dict(row) for row in rows}
    except Exception:
        return {}


def _load_pyq_profiles(database_path: str, exam_id: str) -> dict[str, dict]:
    profiles: dict[str, dict] = defaultdict(lambda: {"count": 0, "years": Counter(), "stages": Counter(), "papers": Counter(), "terms": Counter()})
    try:
        with sqlite3.connect(database_path) as db:
            rows = db.execute("""SELECT q.question_text,q.topic_ids_json,d.cycle_year,d.stage,d.paper_code
                FROM pyq_questions q JOIN resource_documents d ON d.id=q.document_id
                WHERE q.review_status='approved' AND d.exam_id=? ORDER BY d.cycle_year DESC LIMIT 5000""", (exam_id,)).fetchall()
    except Exception:
        return profiles
    for question_text, topic_ids_json, year, stage, paper_code in rows:
        try:
            topic_ids = json.loads(topic_ids_json or "[]")
        except (TypeError, ValueError):
            topic_ids = []
        terms = Counter(_tokens(question_text or ""))
        for topic_id in set(topic_ids):
            entry = profiles[topic_id]
            entry["count"] += 1
            if year is not None:
                entry["years"][int(year)] += 1
            if stage:
                entry["stages"][stage] += 1
            if paper_code:
                entry["papers"][paper_code] += 1
            entry["terms"].update(terms)
    return profiles


def _phrase_hits(text: str, phrases: tuple[str, ...] | list[str]) -> list[str]:
    normal = " " + re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip() + " "
    return [phrase for phrase in phrases if phrase and (" " + re.sub(r"[^a-z0-9]+", " ", phrase.lower()).strip() + " ") in normal]


def _node_evidence(
    exam_id: str, domain_id: str, syllabus_nodes: dict[str, dict], topic_id: str | None = None
) -> list[dict]:
    node_ids = list(DOMAIN_NODES.get(exam_id, {}).get(domain_id, ()))
    # Add only the granular syllabus nodes tagged to this exact taxonomy topic.
    # Do not let sibling Geology/Forestry topics contaminate one another's evidence.
    if exam_id == "upsc_ifos" and domain_id in {"ifos.forestry", "ifos.geology"} and topic_id:
        node_ids.extend(
            node_id for node_id, node in syllabus_nodes.items()
            if node.get("exam_id") == exam_id
            and node.get("taxonomy_topic_id") == topic_id
        )
    return [syllabus_nodes[node_id] for node_id in dict.fromkeys(node_ids) if node_id in syllabus_nodes]


def _score_topic(
    title: str,
    summary: str,
    topic: dict,
    profile: dict,
    node_evidence: list[dict],
    max_pyq_count: int,
) -> dict | None:
    text = f"{title} {summary}".lower()
    phrases = [topic["label"], *ALIASES.get(topic["topic_id"], ())]
    syllabus_phrases = [topic["label"], *[node["title"] for node in node_evidence]]
    phrase_hits = _phrase_hits(text, tuple(dict.fromkeys(phrases)))
    syllabus_hits = _phrase_hits(text, tuple(dict.fromkeys(syllabus_phrases)))
    topic_terms = set(_tokens(" ".join([topic["label"], topic["domain_name"], *[node["title"] for node in node_evidence]])))
    topic_terms.update(token for phrase in ALIASES.get(topic["topic_id"], ()) for token in _tokens(phrase))
    news_terms = set(_tokens(text))
    token_hits = sorted(topic_terms & news_terms)
    token_score = min(1.0, len(token_hits) / max(2, min(5, len(topic_terms))))
    pyq_terms = profile.get("terms", Counter())
    pyq_total = sum(pyq_terms.values())
    pyq_hits = sorted(token for token in news_terms if token in pyq_terms and pyq_terms[token] >= 2)
    pyq_score = min(1.0, len(pyq_hits) / max(2, min(6, len(pyq_terms)))) if pyq_total else 0.0
    phrase_score = 1.0 if phrase_hits else 0.0
    pattern_score = min(1.0, math.log1p(profile.get("count", 0)) / math.log1p(max(1, max_pyq_count)))
    score = min(0.99, 0.43 * phrase_score + 0.27 * token_score + 0.22 * pyq_score + 0.08 * pattern_score)
    if score < 0.29 or not (phrase_hits or len(token_hits) >= 2 or len(pyq_hits) >= 2):
        return None
    matched = list(dict.fromkeys(phrase_hits + syllabus_hits + token_hits + pyq_hits))[:12]
    return {
        "topic_id": topic["topic_id"],
        "label": topic["label"],
        "domain_id": topic["domain_id"],
        "score": round(score, 3),
        "phrase_hits": phrase_hits,
        "matched_terms": matched,
        "pyq_support_count": int(profile.get("count", 0)),
        "pyq_year_counts": dict(profile.get("years", {})),
        "pyq_stage_counts": dict(profile.get("stages", {})),
        "pyq_paper_counts": dict(profile.get("papers", {})),
        "syllabus_nodes": node_evidence,
    }


def _exam_allows_topic(exam_id: str, domain_id: str) -> bool:
    return domain_id in DOMAIN_NODES.get(exam_id, {})


def build_relevance_context(database_path: str, exam_ids: list[str] | None = None) -> dict:
    """Load reusable syllabus and approved-PYQ evidence once for a batch of stories."""
    selected_exams = list(exam_ids or EXAMS)
    return {
        "taxonomy": _taxonomy(),
        "syllabus_nodes": _load_syllabus_nodes(database_path),
        "exam_profiles": {
            exam_id: _load_pyq_profiles(database_path, exam_id)
            for exam_id in EXAMS if exam_id in selected_exams
        },
    }


def classify_current_affairs(
    database_path: str, title: str, summary: str, source_exam_ids: list[str],
    context: dict | None = None,
) -> dict:
    """Return evidence-backed, per-exam topic mappings with transparent scores."""
    context = context or build_relevance_context(database_path, source_exam_ids)
    taxonomy = context["taxonomy"]
    syllabus_nodes = context["syllabus_nodes"]
    contexts = {}
    all_domains = []
    all_topics = []
    exam_profiles = context["exam_profiles"]
    for exam_id in EXAMS:
        if exam_id not in source_exam_ids:
            continue
        profiles = exam_profiles.get(exam_id, {})
        max_pyq_count = max((profile["count"] for profile in profiles.values()), default=0)
        scored = []
        for topic in taxonomy:
            if not _exam_allows_topic(exam_id, topic["domain_id"]):
                continue
            nodes = _node_evidence(exam_id, topic["domain_id"], syllabus_nodes, topic["topic_id"])
            profile = profiles.get(topic["topic_id"], {})
            item = _score_topic(title, summary, topic, profile, nodes, max_pyq_count)
            if item:
                scored.append(item)
        # Keep the most specific, best-supported syllabus tags rather than every sibling.
        scored.sort(key=lambda item: (item["score"], item["pyq_support_count"], item["topic_id"]), reverse=True)
        selected = []
        per_domain = Counter()
        for item in scored:
            if per_domain[item["domain_id"]] >= 3 or len(selected) >= 7:
                continue
            selected.append(item)
            per_domain[item["domain_id"]] += 1
        if not selected:
            continue
        domain_ids = list(dict.fromkeys(item["domain_id"] for item in selected))
        all_domains.extend(domain_ids)
        topic_ids = [item["topic_id"] for item in selected]
        all_topics.extend(topic_ids)
        node_map = {}
        stage_papers = []
        for item in selected:
            for node in item["syllabus_nodes"]:
                node_map[node["node_id"]] = node
                stage_papers.append({
                    "stage": node["stage"], "paper_code": node["paper_code"],
                    "node_id": node["node_id"], "title": node["title"],
                    "source_id": node["source_id"], "source_locator": node["source_locator"],
                })
        pyq_count = sum(item["pyq_support_count"] for item in selected)
        score = round(sum(item["score"] for item in selected) / len(selected), 3)
        confidence = round(min(0.97, 0.48 + score * 0.48), 3)
        strongest = selected[0]["score"]
        relevance = "high" if strongest >= 0.72 and pyq_count >= 2 else "medium" if strongest >= 0.48 else "low"
        topic_labels = ", ".join(item["label"] for item in selected[:5])
        papers = ", ".join(dict.fromkeys(f'{p["stage"]}: {p["paper_code"]}' for p in stage_papers))
        exam_lens = "General Studies" if exam_id == "upsc_cse" else "common General Studies screening and relevant specialist areas" if exam_id == "upsc_ifos" else "PCS General Studies" if exam_id == "uppsc_pcs" else "ACF/RFO General Studies and specialist areas"
        note = (
            f"{EXAM_LABELS[exam_id]} {exam_lens} relevance: {topic_labels}. "
            f"Mapped syllabus papers: {papers or 'taxonomy-linked syllabus areas'}. "
            + ("Uttar Pradesh-specific syllabus context is matched. " if "up.state_specific" in domain_ids else "")
            + f"Supported by {pyq_count} approved PYQ tag occurrences in the indexed catalogue; "
            "frequency is descriptive, not a prediction of future paper weightage."
        )
        contexts[exam_id] = {
            "topic_ids": topic_ids,
            "exam_note": note,
            "relevance_level": relevance,
            "confidence": confidence,
            "relevance_score": score,
            "pyq_support_count": pyq_count,
            "syllabus_node_ids": list(node_map),
            "stage_relevance": [list(value) for value in sorted({(p["stage"], p["paper_code"]) for p in stage_papers})],
            "evidence": {
                "classifier_version": CLASSIFIER_VERSION,
                "topics": selected,
                "syllabus_nodes": list(node_map.values()),
                "pyq_support_count": pyq_count,
                "pyq_year_counts": dict(sum((Counter(item["pyq_year_counts"]) for item in selected), Counter())),
                "method": "syllabus phrase/token overlap + approved-PYQ vocabulary similarity + descriptive topic frequency",
                "limitations": [
                    "PYQ evidence reflects only approved and currently indexed questions with reviewed topic tags.",
                    "Topic frequency is descriptive and is not a prediction or guaranteed exam weightage.",
                    "Syllabus nodes are limited to the currently seeded source cycles; verify the applicable examination notification.",
                ],
            },
        }
    return {
        "domains": list(dict.fromkeys(all_domains)),
        "topic_ids": list(dict.fromkeys(all_topics)),
        "exam_contexts": contexts,
        "exam_ids": list(contexts),
        "confidence": max((item["confidence"] for item in contexts.values()), default=0.0),
        "classifier_version": CLASSIFIER_VERSION,
    }


def relevance_engine_status(database_path: str) -> dict:
    nodes = _load_syllabus_nodes(database_path)
    coverage = {}
    for exam_id in EXAMS:
        try:
            with sqlite3.connect(database_path) as db:
                counts = db.execute("""SELECT COUNT(*),COUNT(DISTINCT cycle_year)
                    FROM resource_documents WHERE exam_id=?""", (exam_id,)).fetchone()
                approved = db.execute("""SELECT COUNT(*),
                    SUM(CASE WHEN q.topic_ids_json IS NOT NULL AND q.topic_ids_json NOT IN ('[]','null','') THEN 1 ELSE 0 END)
                    FROM pyq_questions q JOIN resource_documents d ON d.id=q.document_id
                    WHERE d.exam_id=? AND q.review_status='approved'""", (exam_id,)).fetchone()
        except Exception:
            counts, approved = (0, 0), (0, 0)
        coverage[exam_id] = {
            "syllabus_node_count": sum(1 for node in nodes.values() if node["exam_id"] == exam_id),
            "registered_pyq_paper_count": int(counts[0] or 0),
            "indexed_pyq_cycle_count": int(counts[1] or 0),
            "approved_pyq_question_count": int(approved[0] or 0),
            "approved_topic_tagged_pyq_question_count": int(approved[1] or 0),
            "pyq_evidence_available": int(approved[1] or 0) > 0,
        }
    return {
        "classifier_version": CLASSIFIER_VERSION,
        "method": "deterministic syllabus + approved-PYQ hybrid; no paid AI dependency",
        "exams": coverage,
        "safeguards": [
            "Only human-approved PYQs contribute to learned topic vocabulary and frequency.",
            "News items remain pending editorial review; classification never approves a story.",
            "Low-confidence or unmatched items are not broadcast to every exam.",
            "PYQ frequency is not presented as a prediction.",
        ],
    }
