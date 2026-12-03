"""Conservative automatic classification for official PYQ discovery.

Paper metadata is inferred only when the official link text/URL contains enough
explicit evidence. Question tags are suggestions and never auto-approve content.
"""
from __future__ import annotations

import re
from urllib.parse import unquote, urlparse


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
