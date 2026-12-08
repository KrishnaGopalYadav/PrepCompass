"""Rights-gated official PDF acquisition, extraction and OCR for source documents.

PDFs remain link-only unless an operator supplies an explicit reuse policy with a
license/public-domain basis, evidence URL and document URL prefix. No licence is
inferred from a publisher being a government body.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx
from pypdf import PdfReader

from app import db
from app.document_pipeline import OCR_AVAILABLE
from app.source_acquisition import _publisher_robots_allows, _safe_source_url, _publisher_hosts_match

MAX_PDF_BYTES = 15 * 1024 * 1024
MAX_PDF_PAGES = 500
STORAGE_ROOT = Path(os.getenv("PREPCOMPASS_DOCUMENTS_PATH", "/app/data/documents")) / "official-sources"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_source_pdf_schema(database_path: str) -> None:
    from app.source_acquisition import ensure_source_acquisition_schema
    ensure_source_acquisition_schema(database_path)
    with db.connect(database_path) as connection:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(source_ingestion_documents)")}
        additions = {
            "rights_basis": "TEXT NOT NULL DEFAULT ''",
            "rights_evidence_url": "TEXT NOT NULL DEFAULT ''",
            "rights_verified_at": "TEXT",
            "rights_policy_managed": "INTEGER NOT NULL DEFAULT 0",
            "storage_path": "TEXT",
            "document_hash": "TEXT",
            "page_count": "INTEGER",
            "document_next_attempt_at": "TEXT",
            "document_last_checked_at": "TEXT",
            "document_retry_count": "INTEGER NOT NULL DEFAULT 0",
        }
        for name, definition in additions.items():
            if name not in columns:
                connection.execute(f"ALTER TABLE source_ingestion_documents ADD COLUMN {name} {definition}")
        connection.execute("""CREATE TABLE IF NOT EXISTS source_document_pages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            document_id INTEGER NOT NULL REFERENCES source_ingestion_documents(id) ON DELETE CASCADE,
            page_number INTEGER NOT NULL,
            text_content TEXT NOT NULL DEFAULT '',
            text_hash TEXT NOT NULL,
            extraction_method TEXT NOT NULL,
            char_count INTEGER NOT NULL,
            UNIQUE(document_id,page_number)
        )""")
        connection.execute("""CREATE TABLE IF NOT EXISTS source_document_file_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            document_id INTEGER NOT NULL REFERENCES source_ingestion_documents(id) ON DELETE CASCADE,
            version_number INTEGER NOT NULL,
            document_hash TEXT NOT NULL,
            storage_path TEXT NOT NULL,
            page_count INTEGER NOT NULL,
            extraction_status TEXT NOT NULL,
            ocr_status TEXT NOT NULL,
            captured_at TEXT NOT NULL,
            UNIQUE(document_id,version_number),
            UNIQUE(document_id,document_hash)
        )""")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_source_document_pages ON source_document_pages(document_id,page_number)")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_source_pdf_due ON source_ingestion_documents(document_kind,rights_status,document_next_attempt_at)")
        connection.commit()


def load_reuse_policy(policy: dict | None = None) -> dict:
    if policy is not None:
        raw = policy
    else:
        raw_text = os.getenv("PREPCOMPASS_SOURCE_REUSE_POLICY_JSON", "").strip()
        if not raw_text:
            return {}
        try:
            raw = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise ValueError("PREPCOMPASS_SOURCE_REUSE_POLICY_JSON is not valid JSON") from exc
    if not isinstance(raw, dict):
        raise ValueError("Source reuse policy must be a JSON object keyed by source_id")
    validated = {}
    for source_id, item in raw.items():
        if not isinstance(source_id, str) or not re.fullmatch(r"[a-zA-Z0-9._-]{2,100}", source_id):
            raise ValueError("Invalid source ID in reuse policy")
        if not isinstance(item, dict):
            raise ValueError(f"Reuse policy for {source_id} must be an object")
        status = item.get("rights_status")
        basis = str(item.get("rights_basis", "")).strip()
        license_url = str(item.get("license_url", "")).strip()
        prefixes = item.get("document_url_prefixes", [])
        if status not in {"licensed", "public_domain"}:
            raise ValueError(f"Reuse policy for {source_id} must specify licensed or public_domain")
        if len(basis) < 12 or urlparse(license_url).scheme != "https" or not urlparse(license_url).hostname:
            raise ValueError(f"Reuse policy for {source_id} requires a documented rights basis and HTTPS evidence URL")
        if not isinstance(prefixes, list) or not prefixes:
            raise ValueError(f"Reuse policy for {source_id} requires document_url_prefixes")
        clean_prefixes = []
        for prefix in prefixes:
            parsed = urlparse(str(prefix))
            if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
                raise ValueError(f"Reuse policy for {source_id} contains an invalid URL prefix")
            clean_prefixes.append(str(prefix))
        validated[source_id] = {"rights_status": status, "rights_basis": basis[:1000],
                                 "license_url": license_url, "document_url_prefixes": clean_prefixes}
    return validated


def apply_reuse_policy(database_path: str, policy: dict) -> dict:
    ensure_source_pdf_schema(database_path)
    paths_to_remove = []
    with db.connect(database_path) as connection:
        connection.row_factory = db.Row
        docs = [dict(row) for row in connection.execute("""SELECT d.id,d.source_id,d.document_url,
            d.rights_status,d.rights_policy_managed,d.rights_basis,d.rights_evidence_url,
            d.document_kind,d.storage_path,s.landing_url
            FROM source_ingestion_documents d JOIN resource_sources s ON s.source_id=d.source_id
            """).fetchall()]
        allowed = reset = enabled = 0
        for doc in docs:
            entry = policy.get(doc["source_id"])
            host = (urlparse(doc["landing_url"] or "").hostname or "").lower()
            from app.source_acquisition import _publisher_hosts_match
            matches = bool(entry and any(doc["document_url"].startswith(prefix) and
                _publisher_hosts_match(urlparse(prefix).hostname or "", host)
                for prefix in entry["document_url_prefixes"]))
            if matches:
                changed = (doc["rights_status"] != entry["rights_status"] or
                           doc.get("rights_basis","") != entry["rights_basis"] or
                           doc.get("rights_evidence_url","") != entry["license_url"])
                connection.execute("""UPDATE source_ingestion_documents SET rights_status=?,
                    rights_basis=?,rights_evidence_url=?,
                    rights_verified_at=CASE WHEN ? THEN ? ELSE rights_verified_at END,
                    rights_policy_managed=1 WHERE id=?""",
                    (entry["rights_status"],entry["rights_basis"],entry["license_url"],
                     int(changed),now_iso(),doc["id"]))
                allowed += 1
                enabled += int(changed)
            elif doc["rights_policy_managed"]:
                if doc.get("document_kind") == "pdf_reference" and doc.get("storage_path"):
                    paths_to_remove.append(doc["storage_path"])
                if doc.get("document_kind") == "pdf_reference":
                    for version in connection.execute("SELECT storage_path FROM source_document_file_versions WHERE document_id=?",
                                                      (doc["id"],)).fetchall():
                        if version[0]:
                            paths_to_remove.append(version[0])
                    connection.execute("DELETE FROM source_document_file_versions WHERE document_id=?", (doc["id"],))
                    connection.execute("DELETE FROM source_document_pages WHERE document_id=?", (doc["id"],))
                    # If this PDF was also a versioned official syllabus source, purge
                    # its extracted text and AI deltas when reuse rights are revoked.
                    syllabus_table = connection.execute("PRAGMA table_info(syllabus_sources)").fetchall()
                    proposal_table = connection.execute("PRAGMA table_info(syllabus_change_proposals)").fetchall()
                    version_table = connection.execute("PRAGMA table_info(syllabus_document_content_versions)").fetchall()
                    if syllabus_table and proposal_table and version_table:
                        syllabus_sources = connection.execute(
                            "SELECT source_id FROM syllabus_sources WHERE document_url=?", (doc["document_url"],)
                        ).fetchall()
                        for syllabus_source in syllabus_sources:
                            connection.execute("DELETE FROM syllabus_change_proposals WHERE source_id=?", (syllabus_source[0],))
                            connection.execute("DELETE FROM syllabus_document_content_versions WHERE source_id=?", (syllabus_source[0],))
                else:
                    connection.execute("UPDATE source_ingestion_document_versions SET excerpt_text='' WHERE document_id=?",
                                       (doc["id"],))
                connection.execute("""UPDATE source_ingestion_documents SET rights_status='link_only',
                    rights_basis='',rights_evidence_url='',rights_verified_at=NULL,rights_policy_managed=0,
                    storage_path=NULL,document_hash=NULL,page_count=NULL,extraction_status='metadata_only',
                    ocr_status='pending_rights_check',document_next_attempt_at=NULL,document_last_checked_at=NULL,
                    excerpt_text=''
                    WHERE id=?""", (doc["id"],))
                reset += 1
    root = STORAGE_ROOT.resolve()
    for stored_path in paths_to_remove:
        try:
            candidate = Path(stored_path).resolve()
            if candidate.is_relative_to(root):
                candidate.unlink(missing_ok=True)
        except (OSError, ValueError):
            continue
    return {"policy_entries": len(policy), "documents_rights_eligible": allowed,
            "documents_rights_enabled": enabled,"documents_rights_revoked": reset}


def _download_pdf(url: str, expected_host: str, max_bytes: int = MAX_PDF_BYTES) -> bytes:
    current = _safe_source_url(url, expected_host)
    if not _publisher_hosts_match(urlparse(current).hostname or "", expected_host):
        raise ValueError("PDF host differs from the registered publisher host")
    chunks = []
    total = 0
    with httpx.Client(timeout=25.0, follow_redirects=False,
                      headers={"User-Agent": "PrepCompass-Official-PDF-Ingest/1.0"}) as client:
        for _ in range(6):
            if not _publisher_robots_allows(current, expected_host):
                raise ValueError("Publisher robots.txt disallows this PDF")
            with client.stream("GET", current) as response:
                if response.status_code in {301,302,303,307,308}:
                    location = response.headers.get("location", "")
                    if not location:
                        raise ValueError("PDF publisher returned an empty redirect")
                    current = _safe_source_url(urljoin(current, location), expected_host)
                    if not _publisher_hosts_match(urlparse(current).hostname or "", expected_host):
                        raise ValueError("PDF redirect left the registered publisher host")
                    continue
                if response.status_code != 200:
                    raise ValueError(f"PDF publisher returned HTTP {response.status_code}")
                content_type = response.headers.get("content-type","").split(";",1)[0].lower()
                if content_type not in {"application/pdf","application/octet-stream","binary/octet-stream"}:
                    raise ValueError("Publisher response is not identified as a PDF")
                declared = response.headers.get("content-length")
                if declared and int(declared) > max_bytes:
                    raise ValueError("PDF exceeds the 15 MB acquisition limit")
                for chunk in response.iter_bytes():
                    total += len(chunk)
                    if total > max_bytes:
                        raise ValueError("PDF exceeds the 15 MB acquisition limit")
                    chunks.append(chunk)
                break
        else:
            raise ValueError("PDF redirect limit exceeded")
    raw = b"".join(chunks)
    if len(raw) < 8 or not raw.startswith(b"%PDF-"):
        raise ValueError("Publisher did not return a valid PDF")
    return raw


def _extract_pages(raw: bytes) -> tuple[list[tuple[int,str,str]], str]:
    reader = PdfReader(io.BytesIO(raw), strict=False)
    if reader.is_encrypted:
        raise ValueError("Encrypted PDFs cannot be processed")
    if len(reader.pages) > MAX_PDF_PAGES:
        raise ValueError("PDF exceeds the 500-page processing limit")
    pages = []
    ocr_used = False
    pdf_doc = None
    if OCR_AVAILABLE:
        import fitz
        import pytesseract
        from PIL import Image
        pdf_doc = fitz.open(stream=raw, filetype="pdf")
    try:
        for page_no, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            method = "text" if text else "no_text"
            if len(text) < 80 and pdf_doc is not None:
                pix = pdf_doc[page_no-1].get_pixmap(matrix=fitz.Matrix(2,2), alpha=False)
                ocr_text = pytesseract.image_to_string(Image.open(io.BytesIO(pix.tobytes("png")))).strip()
                if len(ocr_text) > len(text):
                    text, method, ocr_used = ocr_text, "ocr", True
            pages.append((page_no, text[:100000], method))
    finally:
        if pdf_doc is not None:
            pdf_doc.close()
    needs_ocr = any(method == "no_text" for _,_,method in pages)
    ocr_status = ("completed" if ocr_used else "failed") if OCR_AVAILABLE and needs_ocr else "unavailable" if needs_ocr else "not_required"
    return pages, ocr_status


def run_authorised_pdf_acquisition(database_path: str, policy: dict | None = None,
                                   downloader=None, limit: int = 20) -> dict:
    """Apply explicit rights policy, then download/extract only matching official PDFs."""
    ensure_source_pdf_schema(database_path)
    reuse_policy = load_reuse_policy(policy)
    policy_result = apply_reuse_policy(database_path, reuse_policy)
    with db.connect(database_path) as connection:
        connection.row_factory = db.Row
        docs = [dict(row) for row in connection.execute("""SELECT d.*,s.landing_url,s.title AS publisher_title
            FROM source_ingestion_documents d JOIN resource_sources s ON s.source_id=d.source_id
            WHERE d.document_kind='pdf_reference' AND d.content_type='application/pdf'
              AND d.rights_status IN ('licensed','public_domain')
              AND (d.document_next_attempt_at IS NULL OR d.document_next_attempt_at<=?)
              AND (d.document_last_checked_at IS NULL OR d.document_last_checked_at<=?)
            ORDER BY d.fetched_at,d.id LIMIT ?""",
            (now_iso(),(datetime.now(timezone.utc)-timedelta(days=30)).isoformat(),max(1,min(100,limit)))).fetchall()]
    processed = downloaded = pages_saved = failures = skipped = 0
    errors = []
    for doc in docs:
        processed += 1
        try:
            host = (urlparse(doc["landing_url"] or "").hostname or "").lower()
            url = doc["document_url"]
            if not host or not _publisher_hosts_match(urlparse(url).hostname or "", host):
                raise ValueError("PDF URL must remain on the registered publisher host")
            raw = (downloader(url, host) if downloader else _download_pdf(url, host))
            if not isinstance(raw, bytes) or len(raw) < 8 or len(raw) > MAX_PDF_BYTES or not raw.startswith(b"%PDF-"):
                raise ValueError("Downloader did not return a bounded valid PDF")
            digest = hashlib.sha256(raw).hexdigest()
            if doc.get("document_hash") == digest and doc.get("extraction_status") == "extracted_pdf":
                with db.connect(database_path) as connection:
                    connection.execute("""UPDATE source_ingestion_documents SET
                        document_last_checked_at=?,document_next_attempt_at=NULL,last_error=''
                        WHERE id=?""", (now_iso(),doc["id"]))
                skipped += 1
                continue
            pages, ocr_status = _extract_pages(raw)
            extraction_status = "extracted_pdf" if any(text.strip() for _,text,_ in pages) else "needs_ocr"
            safe_source = re.sub(r"[^a-zA-Z0-9._-]", "_", doc["source_id"])
            target_dir = STORAGE_ROOT / safe_source
            target_dir.mkdir(parents=True, exist_ok=True)
            target = target_dir / f"{int(doc['id'])}-{digest[:20]}.pdf"
            target.write_bytes(raw)
            with db.connect(database_path) as connection:
                if doc.get("document_hash") and doc["document_hash"] != digest:
                    version = int(connection.execute("""SELECT COALESCE(MAX(version_number),0)+1
                        FROM source_document_file_versions WHERE document_id=?""",(doc["id"],)).fetchone()[0])
                    connection.execute("""INSERT OR IGNORE INTO source_document_file_versions(
                        document_id,version_number,document_hash,storage_path,page_count,
                        extraction_status,ocr_status,captured_at) VALUES(?,?,?,?,?,?,?,?)""",
                        (doc["id"],version,doc["document_hash"],doc["storage_path"] or "",
                         int(doc["page_count"] or 0),doc["extraction_status"],doc["ocr_status"],now_iso()))
                connection.execute("""DELETE FROM source_document_pages WHERE document_id=?""",(doc["id"],))
                for page_no,text,method in pages:
                    connection.execute("""INSERT INTO source_document_pages(
                        document_id,page_number,text_content,text_hash,extraction_method,char_count)
                        VALUES(?,?,?,?,?,?)""",
                        (doc["id"],page_no,text,hashlib.sha256(text.encode("utf-8")).hexdigest(),method,len(text)))
                    pages_saved += int(bool(text))
                connection.execute("""UPDATE source_ingestion_documents SET storage_path=?,document_hash=?,
                    page_count=?,extraction_status=?,ocr_status=?,document_next_attempt_at=NULL,
                    document_last_checked_at=?,document_retry_count=0,last_error='',fetched_at=? WHERE id=?""",
                    (str(target),digest,len(pages),extraction_status,ocr_status,now_iso(),now_iso(),doc["id"]))
                connection.commit()
            downloaded += 1
        except Exception as exc:
            failures += 1
            attempt = int(doc.get("document_retry_count") or 0) + 1
            delay = min(24*30, 2 ** min(attempt, 10))
            next_attempt = (datetime.now(timezone.utc)+timedelta(hours=delay)).isoformat()
            error = type(exc).__name__ + ": " + str(exc)[:250]
            errors.append(f"document={doc['id']}: {error}")
            with db.connect(database_path) as connection:
                connection.execute("""UPDATE source_ingestion_documents SET document_retry_count=?,
                    document_next_attempt_at=?,last_error=? WHERE id=?""",
                    (attempt,next_attempt,error,doc["id"]))
    return {"status":"completed_with_warnings" if failures else "completed",
            "documents_checked":processed,"pdfs_downloaded":downloaded,
            "text_pages_saved":pages_saved,"provider_failures":0,"download_failures":failures,
            "already_extracted_skipped":skipped,"rights_policy":policy_result,
            "ocr_available":OCR_AVAILABLE,"errors":errors}
