"""Conservative automatic classification for official PYQ discovery.

Paper metadata is inferred only when the official link text/URL contains enough
explicit evidence. Question tags are suggestions and never auto-approve content.
"""
from __future__ import annotations

import re
from urllib.parse import unquote, urlparse

from app.ai_provider import AIProviderError, AIProviderNotConfigured, generate_json


EXAM_IDS = {"upsc_cse", "upsc_ifos", "uppsc_pcs", "uppsc_acf_rfo"}


def _normalise(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", unquote(value or "").lower()).strip()


def infer_paper_metadata(source_id: str, document_url: str, link_text: str = "") -> dict | None:
    """Infer a paper record from official link text and URL; return None if ambiguous."""
    path = urlparse(document_url).path
    evidence = _normalise(" ".join((link_text, path, document_url)))
    if not evidence:
        return None

    year = None
    match = re.search(r"\b(20(?:0\d|1\d|2\d|3\d))\b", evidence)
    if match:
        year = int(match.group(1))
    if year is None:
        match = re.search(r"\bcsp\s*[-_/ ]\s*(\d{2})\b", evidence)
        if match:
            year = 2000 + int(match.group(1))
    if year is None:
        match = re.search(r"\b\d{2}[01]\d[0-3]\d(20\d{2})\b", path)
        if match:
            year = int(match.group(1))

    exam_ids = []
    if source_id.startswith("uppsc"):
        if re.search(r"\b(acf|rfo|assistant conservator|range forest officer)\b", evidence):
            exam_ids = ["uppsc_acf_rfo"]
        elif re.search(r"\b(pcs|combined state|upper subordinate)\b", evidence):
            exam_ids = ["uppsc_pcs"]
        else:
            exam_ids = []
    elif source_id.startswith("upsc"):
        if re.search(r"\b(ifos|indian forest service|forest service main)\b", evidence):
            exam_ids = ["upsc_ifos"]
        elif re.search(r"\b(cse|civil services|csp|general studies|csat)\b", evidence):
            exam_ids = ["upsc_cse"]
        else:
            exam_ids = []

    stage = None
    if re.search(r"\b(preliminary|prelims|prelim|csp)\b", evidence):
        stage = "preliminary"
    elif re.search(r"\b(mains|main examination|main exam|written examination)\b", evidence):
        stage = "mains"
    elif re.search(r"\b(interview|personality test)\b", evidence):
        stage = "interview"

    paper_code = None
    if re.search(r"\b(cs(at)?|civil services aptitude test)\b", evidence):
        paper_code = "CSAT"
    else:
        optional = re.search(r"\b(forestry|geology|agriculture|mathematics|statistics|botany|zoology|chemistry|physics|agricultural engineering|civil engineering|mechanical engineering|electrical engineering|animal husbandry)\s+paper\s*(ii|i|2|1)\b", evidence)
        if optional:
            subject = re.sub(r"\s+", "-", optional.group(1)).upper()
            paper_no = {"I":"I","II":"II","1":"I","2":"II"}[optional.group(2).upper()]
            paper_code = f"{subject}-{paper_no}"
        else:
            paper = re.search(r"(?:general studies|gs)\s*(?:paper\s*)?(vi|iv|v|iii|ii|i|[1-6])\b", evidence)
            if paper:
                roman = paper.group(1).upper()
                paper_code = "GS-" + ({"I":"I","II":"II","III":"III","IV":"IV","V":"V","VI":"VI",
                                       "1":"I","2":"II","3":"III","4":"IV","5":"V","6":"VI"}[roman])
            elif re.search(r"\bgeneral english\b", evidence):
                paper_code = "GENERAL-ENGLISH"
            elif re.search(r"\bgeneral knowledge\b", evidence):
                paper_code = "GENERAL-KNOWLEDGE"
            elif re.search(r"\bessay\b", evidence):
                paper_code = "ESSAY"

    if not (exam_ids and year and stage and paper_code):
        return None

    # UPSC CSE Prelims is also the IFoS screening paper. Store one canonical
    # paper identity here; avoid duplicate per-user mappings for the same URL.

    raw_title = re.sub(r"\s+", " ", link_text).strip(" -|\t\r\n")
    if len(raw_title) < 3:
        exam_label = {"upsc_cse":"UPSC Civil Services Examination","upsc_ifos":"Indian Forest Service Examination",
                      "uppsc_pcs":"UPPSC Combined State / Upper Subordinate Services",
                      "uppsc_acf_rfo":"UPPSC ACF / RFO"}[exam_ids[0]]
        raw_title = f"{exam_label} {year} {stage.title()} {paper_code}"
    language = "hi" if re.search(r"\b(hindi|हिन्दी|हिंदी)\b", (link_text or "").lower()) else "en"
    # All four metadata dimensions must be explicit; this is a candidate, not approval.
    return {
        "exam_ids": exam_ids,
        "cycle_year": year,
        "stage": stage,
        "paper_code": paper_code,
        "title": raw_title[:240],
        "language": language,
        "confidence": 0.9 if link_text and year and paper_code else 0.78,
        "classification_status": "auto_classified_pending_review",
        "rights_status": "permission_pending",
    }



async def infer_paper_metadata_with_ai(source_id: str, document_url: str,
                                       link_text: str = "") -> dict | None:
    """Use configured free/local AI to interpret ambiguous official paper labels.

    Every output dimension is checked against explicit link/URL evidence before it
    can become a candidate mapping. AI is never allowed to invent a year, exam,
    stage or paper code from model knowledge.
    """
    evidence = _normalise(" ".join((link_text, urlparse(document_url).path, document_url)))
    if source_id.startswith("uppsc"):
        allowed_exams = ["uppsc_pcs", "uppsc_acf_rfo"]
    elif source_id.startswith("upsc"):
        allowed_exams = ["upsc_cse", "upsc_ifos"]
    else:
        return None

    year_match = re.search(r"\\b(20(?:0\\d|1\\d|2\\d|3\\d))\\b", evidence)
    if not year_match:
        year_match = re.search(r"\\bcsp\\s*[-_/ ]\\s*(\\d{2})\\b", evidence)
    explicit_year = (int(year_match.group(1)) if year_match and len(year_match.group(1)) == 4
                     else 2000 + int(year_match.group(1)) if year_match else None)
    if explicit_year is None:
        return None

    stage_evidence = {
        "preliminary": bool(re.search(r"\\b(preliminary|prelims|prelim|csp)\\b", evidence)),
        "mains": bool(re.search(r"\\b(mains|main examination|main exam|written examination)\\b", evidence)),
        "interview": bool(re.search(r"\\b(interview|personality test)\\b", evidence)),
    }
    exam_evidence = {
        "upsc_cse": bool(re.search(r"\\b(cse|civil services|csp)\\b", evidence)),
        "upsc_ifos": bool(re.search(r"\\b(ifos|indian forest service|forest service)\\b", evidence)),
        "uppsc_pcs": bool(re.search(r"\\b(pcs|combined state|upper subordinate)\\b", evidence)),
        "uppsc_acf_rfo": bool(re.search(r"\\b(acf|rfo|assistant conservator|range forest officer)\\b", evidence)),
    }
    allowed_exams = [exam for exam in allowed_exams if exam_evidence.get(exam)]
    allowed_stages = [stage for stage, present in stage_evidence.items() if present]
    if not allowed_exams or not allowed_stages:
        return None

    response = await generate_json(
        instructions=(
            "Interpret the official exam-paper link label using only the supplied evidence. "
            "Return exam_id, cycle_year, stage, paper_code, title, language, confidence. "
            "Choose only among allowed_exam_ids and allowed_stages. Do not infer missing facts. "
            "The year, exam name, stage and paper identifier must be explicit in the evidence. "
            "If paper identity is ambiguous, return null for paper_code. Return JSON only."
        ),
        input_data={
            "source_id": source_id, "document_url": document_url,
            "visible_link_text": link_text[:500], "normalized_evidence": evidence[:1200],
            "allowed_exam_ids": allowed_exams, "allowed_stages": allowed_stages,
            "explicit_cycle_year": explicit_year,
        },
        max_output_tokens=1200,
    )
    data = response.get("data", {})
    exam_id = data.get("exam_id")
    stage = data.get("stage")
    paper_code = str(data.get("paper_code") or "").strip().upper()
    if (exam_id not in allowed_exams or stage not in allowed_stages
            or data.get("cycle_year") != explicit_year or not paper_code):
        return None

    paper_evidence = False
    if paper_code == "CSAT":
        paper_evidence = bool(re.search(r"\\b(csat|civil services aptitude test)\\b", evidence))
    elif paper_code.startswith("GS-"):
        paper_no = paper_code[3:]
        paper_evidence = paper_no in {"I", "II", "III", "IV", "V", "VI"} and bool(
            re.search(rf"\\b(general studies|gs)\\s*(paper\\s*)?{paper_no.lower()}\\b", evidence)
        )
    elif paper_code in {"ESSAY", "GENERAL-ENGLISH", "GENERAL-KNOWLEDGE"}:
        token = {"ESSAY":"essay","GENERAL-ENGLISH":"general english",
                 "GENERAL-KNOWLEDGE":"general knowledge"}[paper_code]
        paper_evidence = token in evidence
    else:
        optional_match = re.fullmatch(r"([A-Z-]+)-(I|II)", paper_code)
        if optional_match:
            subject = optional_match.group(1).lower().replace("-", " ")
            roman = optional_match.group(2).lower()
            paper_evidence = subject in evidence and bool(
                re.search(rf"\\bpaper\\s*{roman}\\b", evidence)
            )
    if not paper_evidence:
        return None

    try:
        confidence = max(0.0, min(0.92, float(data.get("confidence", 0) or 0)))
    except (TypeError, ValueError):
        return None
    if confidence < 0.85:
        return None
    title = re.sub(r"\\s+", " ", str(data.get("title") or link_text)).strip()[:240]
    if len(title) < 5:
        return None
    language = str(data.get("language") or "en").lower()
    if language not in {"en", "hi"}:
        language = "en"
    return {
        "exam_ids": [exam_id], "cycle_year": explicit_year, "stage": stage,
        "paper_code": paper_code, "title": title, "language": language,
        "confidence": confidence, "classification_status": "auto_classified_pending_review",
        "rights_status": "permission_pending", "inference_method": "free_local_ai_evidence_validated",
    }
