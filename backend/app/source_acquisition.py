"""Scheduled, provenance-first acquisition of official study-source metadata.

The worker stores bounded text excerpts and link metadata, not whole third-party books
or PDFs. Every record retains the publisher URL, rights basis and automatic taxonomy
mapping. PDF bytes are handled only by the separate rights-aware document pipeline.
"""
from __future__ import annotations

import asyncio
import hashlib
import gzip
import io
import ipaddress
import json
import re
import socket
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse, urldefrag

import httpx

from app import db
from app.base_materials import suggest_syllabus_topic_ids
from app.ai_provider import AIProviderError, AIProviderNotConfigured, generate_json

EXAM_ALIASES = {
    "upsc_cse": ("cse", "civil services", "general studies", "gs"),
    "upsc_ifos": ("ifos", "forest service", "forestry", "forest"),
    "uppsc_pcs": ("pcs", "uppsc", "uttar pradesh", "up state"),
    "uppsc_acf_rfo": ("acf", "rfo", "forest range", "forestry"),
}
MAX_PAGE_BYTES = 2_000_000
MAX_LINKS_PER_SOURCE = 80
EXCERPT_CHARS = 12000
USER_AGENT = "PrepCompass-Study-Source-Indexer/1.0 (+official-source metadata indexing)"
ROBOTS_MAX_BYTES = 512_000
MAX_SITEMAP_BYTES = 2_000_000
_ROBOTS_CACHE: dict[str, tuple[float, str | None]] = {}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_source_acquisition_schema(database_path: str) -> None:
    with db.connect(database_path) as connection:
        connection.execute("""CREATE TABLE IF NOT EXISTS source_ingestion_state (
            source_id TEXT PRIMARY KEY REFERENCES resource_sources(source_id) ON DELETE CASCADE,
            status TEXT NOT NULL DEFAULT 'pending',
            last_attempt_at TEXT,
            last_success_at TEXT,
            next_attempt_at TEXT,
            failure_count INTEGER NOT NULL DEFAULT 0,
            last_error TEXT NOT NULL DEFAULT '',
            documents_seen INTEGER NOT NULL DEFAULT 0
        )""")
        connection.execute("""CREATE TABLE IF NOT EXISTS source_ingestion_documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_id TEXT NOT NULL REFERENCES resource_sources(source_id) ON DELETE CASCADE,
            document_url TEXT NOT NULL,
            title TEXT NOT NULL,
            publisher TEXT NOT NULL,
            page_title TEXT NOT NULL DEFAULT '',
            excerpt_text TEXT NOT NULL DEFAULT '',
            links_json TEXT NOT NULL DEFAULT '[]',
            exam_ids_json TEXT NOT NULL DEFAULT '[]',
            topic_ids_json TEXT NOT NULL DEFAULT '[]',
            classification_confidence REAL NOT NULL DEFAULT 0,
            classification_status TEXT NOT NULL DEFAULT 'pending',
            classification_context_json TEXT NOT NULL DEFAULT '{}',
            rights_status TEXT NOT NULL DEFAULT 'link_only',
            content_hash TEXT NOT NULL,
            fetched_at TEXT NOT NULL,
            published_at TEXT,
            http_status INTEGER,
            extraction_status TEXT NOT NULL DEFAULT 'metadata_only',
            ocr_status TEXT NOT NULL DEFAULT 'not_applicable',
            content_type TEXT NOT NULL DEFAULT 'text/html',
            document_kind TEXT NOT NULL DEFAULT 'publisher_page',
            source_modified_at TEXT,
            last_error TEXT NOT NULL DEFAULT '',
            retry_count INTEGER NOT NULL DEFAULT 0,
            UNIQUE(source_id, document_url)
        )""")
        columns = {row[1] for row in connection.execute("PRAGMA table_info(source_ingestion_documents)")}
        additions = {
            "classification_context_json": "TEXT NOT NULL DEFAULT '{}'",
            "extraction_status": "TEXT NOT NULL DEFAULT 'metadata_only'",
            "ocr_status": "TEXT NOT NULL DEFAULT 'not_applicable'",
            "content_type": "TEXT NOT NULL DEFAULT 'text/html'",
            "document_kind": "TEXT NOT NULL DEFAULT 'publisher_page'",
            "source_modified_at": "TEXT",
            "last_error": "TEXT NOT NULL DEFAULT ''",
            "retry_count": "INTEGER NOT NULL DEFAULT 0",
            "classification_attempts": "INTEGER NOT NULL DEFAULT 0",
            "classification_next_attempt_at": "TEXT",
            "classification_last_attempt_at": "TEXT",
        }
        for column, definition in additions.items():
            if column not in columns:
                connection.execute(f"ALTER TABLE source_ingestion_documents ADD COLUMN {column} {definition}")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_source_ingestion_exam ON source_ingestion_documents(classification_status, source_id)")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_source_ingestion_hash ON source_ingestion_documents(content_hash)")
        connection.execute("""CREATE TABLE IF NOT EXISTS source_ingestion_document_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            document_id INTEGER NOT NULL REFERENCES source_ingestion_documents(id) ON DELETE CASCADE,
            version_number INTEGER NOT NULL,
            title TEXT NOT NULL,
            excerpt_text TEXT NOT NULL,
            links_json TEXT NOT NULL DEFAULT '[]',
            content_hash TEXT NOT NULL,
            extraction_status TEXT NOT NULL,
            content_type TEXT NOT NULL,
            document_kind TEXT NOT NULL,
            http_status INTEGER,
            captured_at TEXT NOT NULL,
            UNIQUE(document_id,version_number),
            UNIQUE(document_id,content_hash)
        )""")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_source_document_versions_doc ON source_ingestion_document_versions(document_id,version_number)")
        connection.commit()


class _PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.links: list[dict[str, str]] = []
        self._skip = 0
        self._anchor_href = ""
        self._anchor_text: list[str] = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag in {"script", "style", "noscript", "svg"}:
            self._skip += 1
        if tag == "a":
            self._anchor_href = values.get("href", "")
            self._anchor_text = []

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript", "svg"} and self._skip:
            self._skip -= 1
        if tag == "a" and self._anchor_href:
            label = re.sub(r"\s+", " ", " ".join(self._anchor_text)).strip()
            if label:
                self.links.append({"label": label[:300], "href": self._anchor_href[:2048]})
            self._anchor_href = ""
            self._anchor_text = []

    def handle_data(self, data):
        text = re.sub(r"\s+", " ", data).strip()
        if not text or self._skip:
            return
        self.parts.append(text)
        if self._anchor_href:
            self._anchor_text.append(text)


def _publisher_hosts_match(first: str, second: str) -> bool:
    """Treat a publisher's www and apex host as the same host, but no other subdomain."""
    left = (first or "").lower().rstrip(".")
    right = (second or "").lower().rstrip(".")
    return left == right or left.removeprefix("www.") == right.removeprefix("www.")


def _allowed_publisher_hosts(expected_host: str | set[str] | tuple[str, ...]) -> set[str]:
    values = {expected_host} if isinstance(expected_host, str) else set(expected_host or ())
    return {str(value).lower().rstrip(".") for value in values if value}


def _publisher_host_is_allowed(host: str, expected_hosts: str | set[str] | tuple[str, ...]) -> bool:
    return any(_publisher_hosts_match(host, expected) for expected in _allowed_publisher_hosts(expected_hosts))


def _safe_source_url(url: str, expected_host: str | set[str] | tuple[str, ...]) -> str:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower().rstrip(".")
    if parsed.scheme != "https" or not host or parsed.username or parsed.password or parsed.port not in (None, 443):
        raise ValueError("Only credential-free HTTPS source URLs on the default port are accepted")
    if not _publisher_host_is_allowed(host, expected_host):
        raise ValueError("Source URL host is outside the registered publisher host")
    try:
        addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        for address in addresses:
            ip = ipaddress.ip_address(address[4][0])
            if not ip.is_global:
                raise ValueError("Source host resolves to a non-public network")
    except socket.gaierror as exc:
        raise ValueError("Source host could not be resolved") from exc
    return url


def _exam_ids(scope: str) -> list[str]:
    value = (scope or "").lower()
    selected = [exam for exam, aliases in EXAM_ALIASES.items()
                if any(alias in value for alias in aliases)]
    if not selected or "general studies" in value or value.strip() in {"gs", "all exams"}:
        return ["upsc_cse", "upsc_ifos", "uppsc_pcs", "uppsc_acf_rfo"]
    if "cse" in value and "ifos" in value:
        selected = list(dict.fromkeys([*selected, "upsc_cse", "upsc_ifos"]))
    if "pcs" in value and "acf" in value:
        selected = list(dict.fromkeys([*selected, "uppsc_pcs", "uppsc_acf_rfo"]))
    return selected


def _classify(title: str, excerpt: str, scope: str) -> tuple[list[str], list[str], float]:
    exams = _exam_ids(scope)
    topics: list[str] = []
    confidence = 0.0
    for exam in exams:
        suggestions = suggest_syllabus_topic_ids(title, excerpt[:2500], exam, limit=3)
        if suggestions:
            confidence = max(confidence, float(suggestions[0]["confidence"]))
            for item in suggestions:
                if item["topic_id"] not in topics:
                    topics.append(item["topic_id"])
    return exams, topics[:8], min(1.0, confidence)


def robots_policy_allows(robots_text: str, url: str) -> bool:
    """Evaluate RFC-style allow/disallow rules; the most specific matching rule wins."""
    parsed_url = urlparse(url)
    target = parsed_url.path or "/"
    if parsed_url.query:
        target += "?" + parsed_url.query
    groups: list[tuple[list[str], list[tuple[str, str]]]] = []
    agents: list[str] = []
    rules: list[tuple[str, str]] = []
    active = False
    for raw_line in (robots_text or "").splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        field, value = (part.strip() for part in line.split(":", 1))
        field = field.lower()
        if field == "user-agent":
            if active and rules:
                groups.append((agents, rules))
                agents, rules, active = [], [], False
            agents.append(value.lower())
            active = True
        elif field in {"allow", "disallow"} and active:
            if value:
                rules.append((field, value))
    if agents:
        groups.append((agents, rules))
    crawler = USER_AGENT.lower()
    matching = [group for group in groups if any(agent == "*" or agent in crawler for agent in group[0])]
    if not matching:
        return True
    specific = [group for group in matching if any(agent != "*" for agent in group[0])]
    selected = specific or [group for group in matching if "*" in group[0]]
    applicable = []
    for _, group_rules in selected:
        for directive, pattern in group_rules:
            escaped = re.escape(pattern).replace(r"\*", ".*")
            if pattern.endswith("$"):
                escaped = escaped[:-2] + "$"
            else:
                escaped = "^" + escaped
            try:
                if re.search(escaped, target):
                    applicable.append((len(pattern.rstrip("$").replace("*", "")), directive))
            except re.error:
                continue
    if not applicable:
        return True
    longest = max(length for length, _ in applicable)
    return any(directive == "allow" for length, directive in applicable if length == longest)


def _publisher_robots_allows(url: str, expected_host: str | set[str] | tuple[str, ...]) -> bool:
    """Fail closed on inaccessible robots policy; cache successful policy for one hour."""
    host = (urlparse(url).hostname or "").lower()
    cached = _ROBOTS_CACHE.get(host)
    now = datetime.now(timezone.utc).timestamp()
    if cached and cached[0] > now:
        policy = cached[1]
        return policy is None or robots_policy_allows(policy, url)
    robots_url = f"https://{host}/robots.txt"
    _safe_source_url(robots_url, expected_host)
    with httpx.Client(timeout=12.0, follow_redirects=False,
                       headers={"User-Agent": USER_AGENT}) as client:
        response = client.get(robots_url)
    if response.status_code in {404, 410}:
        _ROBOTS_CACHE[host] = (now + 3600, None)
        return True
    if response.status_code in {401, 403}:
        raise ValueError("Publisher robots policy denies automated access")
    if response.status_code != 200:
        raise ValueError(f"Publisher robots policy unavailable (HTTP {response.status_code}); acquisition paused")
    if len(response.content) > ROBOTS_MAX_BYTES:
        raise ValueError("Publisher robots.txt exceeds the safety limit")
    _ROBOTS_CACHE[host] = (now + 3600, response.text)
    return robots_policy_allows(response.text, url)


def _publisher_sitemap_urls(landing_url: str, expected_host: str | set[str] | tuple[str, ...], limit: int = 80) -> list[str]:
    """Discover same-publisher URLs from robots.txt sitemaps, with strict bounds."""
    host = (urlparse(landing_url).hostname or "").lower()
    cached = _ROBOTS_CACHE.get(host)
    robots_text = cached[1] if cached and cached[0] > datetime.now(timezone.utc).timestamp() else None
    if robots_text is None:
        robots_url = f"https://{host}/robots.txt"
        _safe_source_url(robots_url, expected_host)
        with httpx.Client(timeout=12.0, follow_redirects=False,
                           headers={"User-Agent": USER_AGENT}) as client:
            response = client.get(robots_url)
        if response.status_code in {404, 410}:
            _ROBOTS_CACHE[host] = (datetime.now(timezone.utc).timestamp() + 3600, None)
            return []
        if response.status_code != 200 or len(response.content) > ROBOTS_MAX_BYTES:
            return []
        robots_text = response.text
        _ROBOTS_CACHE[host] = (datetime.now(timezone.utc).timestamp() + 3600, robots_text)
    sitemap_urls = []
    for line in robots_text.splitlines():
        if line.strip().lower().startswith("sitemap:"):
            sitemap_url = line.split(":", 1)[1].strip()
            try:
                parsed = urlparse(_safe_source_url(sitemap_url, expected_host))
                if parsed.hostname and _publisher_host_is_allowed(parsed.hostname, expected_host):
                    sitemap_urls.append(sitemap_url)
            except ValueError:
                continue
    discovered: list[str] = []
    seen_sitemaps: set[str] = set()
    while sitemap_urls and len(seen_sitemaps) < 3 and len(discovered) < limit:
        sitemap_url = sitemap_urls.pop(0)
        if sitemap_url in seen_sitemaps or not _publisher_robots_allows(sitemap_url, expected_host):
            continue
        seen_sitemaps.add(sitemap_url)
        try:
            with httpx.Client(timeout=15.0, follow_redirects=False,
                               headers={"User-Agent": USER_AGENT}) as client:
                response = client.get(sitemap_url)
            if response.status_code != 200 or len(response.content) > 2_000_000:
                continue
            sitemap_bytes = response.content
            if sitemap_url.lower().endswith(".gz") or response.headers.get("content-type","").lower().startswith("application/gzip"):
                with gzip.GzipFile(fileobj=io.BytesIO(sitemap_bytes)) as compressed:
                    sitemap_bytes = compressed.read(MAX_SITEMAP_BYTES + 1)
            if len(sitemap_bytes) > MAX_SITEMAP_BYTES:
                continue
            root = ET.fromstring(sitemap_bytes)
            for element in root.iter():
                if element.tag.rsplit("}", 1)[-1] not in {"loc"} or not element.text:
                    continue
                target = element.text.strip()
                try:
                    _safe_source_url(target, expected_host)
                except ValueError:
                    continue
                if not _publisher_host_is_allowed(urlparse(target).hostname or "", expected_host):
                    continue
                if target.lower().endswith(".xml") or "sitemap" in target.lower():
                    if target not in seen_sitemaps and target not in sitemap_urls and len(seen_sitemaps) + len(sitemap_urls) < 3:
                        sitemap_urls.append(target)
                elif target not in discovered:
                    discovered.append(target)
                    if len(discovered) >= limit:
                        break
        except (httpx.HTTPError, ET.ParseError, ValueError):
            continue
    return discovered[:limit]


def _fetch_page(url: str, expected_host: str | set[str] | tuple[str, ...]) -> tuple[str, int]:
    safe_url = _safe_source_url(url, expected_host)
    if not _publisher_robots_allows(safe_url, expected_host):
        raise ValueError("Publisher robots.txt disallows this URL")
    with httpx.Client(timeout=25.0, follow_redirects=False, headers={"User-Agent": USER_AGENT}) as client:
        response = client.get(safe_url)
        if response.status_code in {301, 302, 303, 307, 308}:
            location = response.headers.get("location", "")
            redirected = urljoin(safe_url, location)
            _safe_source_url(redirected, expected_host)
            if not _publisher_robots_allows(redirected, expected_host):
                raise ValueError("Publisher robots.txt disallows redirected URL")
            response = client.get(redirected)
            if response.is_redirect:
                raise ValueError("Publisher returned multiple redirects; acquisition stopped")
        response.raise_for_status()
        media_type = response.headers.get("content-type", "").split(";", 1)[0].lower()
        if media_type not in {"text/html", "application/xhtml+xml"}:
            raise ValueError("Publisher landing page is not HTML; binary acquisition is handled separately")
        if len(response.content) > MAX_PAGE_BYTES:
            raise ValueError("Publisher landing page exceeds the 2 MB safety limit")
        return response.text, response.status_code


def _record_page(connection, source: dict, url: str, title: str, excerpt: str,
                 links: list[dict[str, str]], status_code: int,
                 extraction_status: str = "metadata_only",
                 content_type: str = "text/html",
                 document_kind: str = "publisher_page") -> None:
    exams, topics, confidence = _classify(title, excerpt, source.get("exam_scope", ""))
    if confidence < 0.55:
        topics = []
    previous = connection.execute("""SELECT id,title,excerpt_text,links_json,content_hash,
        extraction_status,content_type,document_kind,http_status,document_hash,storage_path,
        page_count,ocr_status,rights_status
        FROM source_ingestion_documents WHERE source_id=? AND document_url=?""",
        (source["source_id"],url)).fetchone()
    digest = hashlib.sha256((title + "\n" + excerpt).encode("utf-8")).hexdigest()
    effective_extraction_status = extraction_status
    effective_ocr_status = "not_applicable" if content_type.startswith("text/") else "pending_rights_check"
    if (document_kind == "pdf_reference" and previous and previous[9] and
            previous[13] in {"licensed","public_domain"}):
        effective_extraction_status = "extracted_pdf"
        effective_ocr_status = previous[12] or "not_required"
    connection.execute("""INSERT INTO source_ingestion_documents(
        source_id,document_url,title,publisher,page_title,excerpt_text,links_json,
        exam_ids_json,topic_ids_json,classification_confidence,classification_status,
        rights_status,content_hash,fetched_at,http_status,extraction_status,ocr_status,
        content_type,document_kind)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(source_id,document_url) DO UPDATE SET
          title=excluded.title,publisher=excluded.publisher,page_title=excluded.page_title,
          excerpt_text=excluded.excerpt_text,links_json=excluded.links_json,
          exam_ids_json=excluded.exam_ids_json,
          topic_ids_json=CASE WHEN source_ingestion_documents.content_hash=excluded.content_hash
              AND source_ingestion_documents.classification_status!='needs_auto_reprocess'
            THEN source_ingestion_documents.topic_ids_json ELSE excluded.topic_ids_json END,
          classification_confidence=CASE WHEN source_ingestion_documents.content_hash=excluded.content_hash
              AND source_ingestion_documents.classification_status!='needs_auto_reprocess'
            THEN source_ingestion_documents.classification_confidence ELSE excluded.classification_confidence END,
          classification_status=CASE WHEN source_ingestion_documents.content_hash=excluded.content_hash
              AND source_ingestion_documents.classification_status!='needs_auto_reprocess'
            THEN source_ingestion_documents.classification_status ELSE excluded.classification_status END,
          classification_context_json=CASE WHEN source_ingestion_documents.content_hash=excluded.content_hash
              AND source_ingestion_documents.classification_status!='needs_auto_reprocess'
            THEN source_ingestion_documents.classification_context_json ELSE '{}' END,
          classification_attempts=CASE WHEN source_ingestion_documents.content_hash=excluded.content_hash
              AND source_ingestion_documents.classification_status!='needs_auto_reprocess'
            THEN source_ingestion_documents.classification_attempts ELSE 0 END,
          classification_last_attempt_at=CASE WHEN source_ingestion_documents.content_hash=excluded.content_hash
              AND source_ingestion_documents.classification_status!='needs_auto_reprocess'
            THEN source_ingestion_documents.classification_last_attempt_at ELSE NULL END,
          classification_next_attempt_at=CASE WHEN source_ingestion_documents.content_hash=excluded.content_hash
              AND source_ingestion_documents.classification_status!='needs_auto_reprocess'
            THEN source_ingestion_documents.classification_next_attempt_at ELSE NULL END,
          content_hash=excluded.content_hash,
          fetched_at=excluded.fetched_at,http_status=excluded.http_status,
          extraction_status=excluded.extraction_status,ocr_status=excluded.ocr_status,
          content_type=excluded.content_type,document_kind=excluded.document_kind,
          last_error='',retry_count=0""",
        (source["source_id"], url, title[:500], source["title"], title[:500], excerpt[:EXCERPT_CHARS],
         json.dumps(links[:MAX_LINKS_PER_SOURCE], ensure_ascii=False), json.dumps(exams),
         json.dumps(topics), confidence, "auto_classified" if topics else "metadata_only",
         "link_only", digest, now_iso(), status_code, effective_extraction_status,
         effective_ocr_status, content_type, document_kind))
    # Preserve the prior representation before the upsert replaces it.
    if previous and previous[4] != digest:
        version = connection.execute(
            "SELECT COALESCE(MAX(version_number),0)+1 FROM source_ingestion_document_versions WHERE document_id=?",
            (int(previous[0]),)).fetchone()[0]
        connection.execute("""INSERT OR IGNORE INTO source_ingestion_document_versions(
            document_id,version_number,title,excerpt_text,links_json,content_hash,
            extraction_status,content_type,document_kind,http_status,captured_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (int(previous[0]),int(version),previous[1],previous[2],previous[3],
             previous[4],previous[5],previous[6],previous[7],previous[8],now_iso()))



def sync_official_syllabus_document_references(database_path: str) -> dict:
    """Register cycle-specific official syllabus PDFs for the rights-gated acquisition queue.

    The syllabus catalogue is the authoritative source of document URLs. This avoids
    relying on fragile portal anchor labels to discover the actual syllabus document.
    Mirrored/unverified sources are deliberately excluded.
    """
    with db.connect(database_path) as connection:
        syllabus_columns = {row[1] for row in connection.execute(
            "PRAGMA table_info(syllabus_sources)"
        ).fetchall()}
        if not syllabus_columns:
            return {"official_sources_seen":0,"references_registered":0,"sources_without_publisher":0}
        sources = [dict(row) for row in connection.execute("""SELECT source_id,exam_id,title,
            document_url,landing_url,verification_status,source_kind,cycle_year
            FROM syllabus_sources
            WHERE verification_status IN ('official_publisher','official_gazette')
            ORDER BY exam_id,cycle_year DESC,source_id""").fetchall()]
        publishers = [dict(row) for row in connection.execute("""SELECT source_id,title,landing_url,exam_scope
            FROM resource_sources WHERE enabled=1""").fetchall()]
    registered = unmatched = 0
    for source in sources:
        try:
            doc = urlparse(source["document_url"] or "")
            landing = urlparse(source["landing_url"] or "")
            if (doc.scheme != "https" or landing.scheme != "https" or not doc.hostname or
                not landing.hostname or doc.hostname.lower() != landing.hostname.lower() or
                doc.username or doc.password or doc.port not in (None,443)):
                continue
            # Prefer the notification registry for syllabus/advertisement PDFs.
            # Several resource records can share the same Commission host (for
            # example PYQ papers and notifications); host equality alone is not
            # enough to select the semantically correct source.
            preferred_source_id = {
                "upsc_cse": "upsc-notifications",
                "upsc_ifos": "upsc-notifications",
                "uppsc_pcs": "uppsc-notifications",
                "uppsc_acf_rfo": "uppsc-notifications",
            }.get(source["exam_id"])
            publisher = next((item for item in publishers
                if item["source_id"] == preferred_source_id),None)
            if publisher is None:
                publisher = next((item for item in publishers
                    if _publisher_hosts_match(
                        urlparse(item["landing_url"] or "").hostname or "", doc.hostname
                    )),None)
            if not publisher:
                unmatched += 1
                continue
            exam_id = source["exam_id"]
            if exam_id not in {"upsc_cse","upsc_ifos","uppsc_pcs","uppsc_acf_rfo"}:
                continue
            digest = hashlib.sha256(source["document_url"].encode("utf-8")).hexdigest()
            with db.connect(database_path) as connection:
                cursor = connection.execute("""INSERT INTO source_ingestion_documents(
                    source_id,document_url,title,publisher,page_title,excerpt_text,links_json,
                    exam_ids_json,topic_ids_json,classification_confidence,classification_status,
                    rights_status,content_hash,fetched_at,extraction_status,ocr_status,
                    content_type,document_kind)
                    VALUES(?,?,?,?,?,'','[]',?,'[]',0,'metadata_only','link_only',?,
                           ?,'metadata_only','pending_rights_check','application/pdf','pdf_reference')
                    ON CONFLICT(source_id,document_url) DO NOTHING""",
                    (publisher["source_id"],source["document_url"],source["title"],
                     publisher["title"],source["title"],json.dumps([exam_id]),digest,now_iso()))
                registered += max(0,cursor.rowcount)
        except (TypeError,ValueError,KeyError):
            continue
    return {"official_sources_seen":len(sources),"references_registered":registered,
            "sources_without_publisher":unmatched}


def run_source_acquisition(database_path: str, fetcher=None, source_ids: list[str] | None = None,
                           batch_size: int = 60, sitemap_discoverer=None) -> dict:
    """Refresh all enabled publisher landing pages; failures back off automatically."""
    ensure_source_acquisition_schema(database_path)
    from app.source_document_pipeline import ensure_source_pdf_schema
    ensure_source_pdf_schema(database_path)
    syllabus_refs = sync_official_syllabus_document_references(database_path)
    started = now_iso()
    with db.connect(database_path) as connection:
        connection.row_factory = db.Row
        query = "SELECT * FROM resource_sources WHERE enabled=1 ORDER BY authority_level,source_id"
        sources = [dict(row) for row in connection.execute(query).fetchall()]
    if source_ids is not None:
        allowed = set(source_ids)
        sources = [source for source in sources if source["source_id"] in allowed]
    checked = succeeded = failed = records = 0
    errors: list[str] = []
    batch_size = max(1, min(60, int(batch_size)))
    for source in sources:
        if checked >= batch_size:
            break
        landing_url = source.get("landing_url") or source.get("canonical_url") or ""
        parsed = urlparse(landing_url)
        host = (parsed.hostname or "").lower()
        if not host or parsed.scheme != "https":
            continue
        # Both publisher URLs are explicitly registered in the source catalogue.
        # Permit redirects between these exact registered hosts (plus www/apex
        # aliases), but never broaden to arbitrary subdomains or third-party CDNs.
        allowed_hosts = {
            (urlparse(value).hostname or "").lower()
            for value in (source.get("landing_url"), source.get("canonical_url"))
            if value and urlparse(value).scheme == "https" and urlparse(value).hostname
        }
        allowed_hosts.add(host)
        source_for_ingestion = {**source, "landing_url": landing_url}
        # Earlier releases rejected legitimate canonical/landing-host redirects.
        # Make only those specific failures immediately retryable after the
        # allowlist correction; preserve failure_count and last_error for audit.
        with db.connect(database_path) as connection:
            connection.execute("""UPDATE source_ingestion_state
                SET next_attempt_at=NULL
                WHERE source_id=? AND status='failed'
                  AND last_error LIKE '%outside the registered publisher host%'""",
                (source["source_id"],))
            state = connection.execute("SELECT next_attempt_at FROM source_ingestion_state WHERE source_id=?",
                                       (source["source_id"],)).fetchone()
        if state and state[0] and state[0] > started:
            continue
        checked += 1
        try:
            source_records = 0
            if fetcher:
                html, status_code = fetcher(landing_url)
            else:
                html, status_code = _fetch_page(landing_url, allowed_hosts)
            parser = _PageParser()
            parser.feed(html)
            page_title = source["title"]
            excerpt = re.sub(r"\s+", " ", " ".join(parser.parts)).strip()
            if len(excerpt) < 80:
                raise ValueError("Publisher page contained too little extractable text")
            clean_links = []
            for link in parser.links:
                target = urldefrag(urljoin(landing_url, link["href"]))[0]
                target_parsed = urlparse(target)
                if target_parsed.scheme != "https" or not target_parsed.hostname:
                    continue
                label = link["label"]
                if len(label) < 4:
                    continue
                clean_links.append({"label": label, "url": target})
            # Augment page links with the publisher's declared sitemap, but keep
            # all candidates on the registered host and within a strict per-source cap.
            # Sitemap entries are first-class crawl candidates, not merely extra
            # anchors. Keep their origin marker so extensionless and opaque CMS URLs
            # are still fetched (subject to the same-host, robots and page-count limits).
            if sitemap_discoverer is not None or not fetcher:
                discover_sitemap = sitemap_discoverer or _publisher_sitemap_urls
                for sitemap_target in discover_sitemap(landing_url, allowed_hosts, limit=80):
                    if sitemap_target == source["landing_url"] or any(item["url"] == sitemap_target for item in clean_links):
                        continue
                    path_label = urlparse(sitemap_target).path.rsplit("/", 1)[-1]
                    label = re.sub(r"[-_]+", " ", path_label.rsplit(".", 1)[0]).strip() or "Official publication"
                    clean_links.append({"label": label[:300], "url": sitemap_target, "sitemap_discovered": True})
                    if len(clean_links) >= MAX_LINKS_PER_SOURCE:
                        break
            clean_links = clean_links[:MAX_LINKS_PER_SOURCE]
            with db.connect(database_path) as connection:
                _record_page(connection, source_for_ingestion, landing_url, page_title,
                             excerpt, clean_links, status_code,
                             extraction_status="extracted_html", content_type="text/html",
                             document_kind="publisher_landing_page")
                extracted_html = 0
                for link in clean_links:
                    label = link["label"]
                    if not link.get("sitemap_discovered") and not re.search(
                        r"pdf|report|publication|annual|survey|syllabus|paper|notification|act|judg|book|textbook|chapter|data|guideline|manual|strategy|plan|policy|scheme|programme|program|budget|statistics|research",
                        label, re.I
                    ):
                        continue
                    target = link["url"]
                    target_parsed = urlparse(target)
                    is_pdf = target_parsed.path.lower().endswith(".pdf") or bool(re.search(r"\bpdf\b", label, re.I))
                    target_host = (target_parsed.hostname or "").lower()
                    excerpt_text = label
                    extraction_status = "metadata_only"
                    content_type = "application/pdf" if is_pdf else "text/html"
                    # Fetch real text only from the registered publisher host. Cross-host
                    # links remain references until their host is independently allowlisted.
                    # PDFs remain link-only until item-level reuse rights are established.
                    if (not is_pdf and _publisher_host_is_allowed(target_host, allowed_hosts)
                            and extracted_html < 8):
                        try:
                            linked_html, linked_status = (fetcher(target) if fetcher
                                else _fetch_page(target, allowed_hosts))
                            linked_parser = _PageParser()
                            linked_parser.feed(linked_html)
                            candidate_text = re.sub(r"\s+", " ", " ".join(linked_parser.parts)).strip()
                            if len(candidate_text) >= 120:
                                excerpt_text = candidate_text
                                extraction_status = "extracted_html"
                                content_type = "text/html"
                                linked_status = int(linked_status)
                                extracted_html += 1
                            else:
                                linked_status = int(linked_status)
                        except Exception:
                            # A failed linked page must not discard the publisher's URL.
                            linked_status = status_code
                    else:
                        linked_status = status_code
                    _record_page(connection, source_for_ingestion, target, label, excerpt_text,
                                 [], linked_status, extraction_status=extraction_status,
                                 content_type=content_type,
                                 document_kind="pdf_reference" if is_pdf else "linked_publication")
                    records += 1
                    source_records += 1
                records += 1
                source_records += 1
                connection.execute("""INSERT INTO source_ingestion_state(
                    source_id,status,last_attempt_at,last_success_at,next_attempt_at,
                    failure_count,last_error,documents_seen)
                    VALUES(?,?,?,?,?,0,'',?)
                    ON CONFLICT(source_id) DO UPDATE SET status='completed',
                    last_attempt_at=excluded.last_attempt_at,last_success_at=excluded.last_success_at,
                    next_attempt_at=excluded.next_attempt_at,failure_count=0,last_error='',
                    documents_seen=excluded.documents_seen""",
                    (source["source_id"], "completed", started, started,
                     (datetime.now(timezone.utc)+timedelta(hours=24)).isoformat(), source_records))
            succeeded += 1
        except Exception as exc:
            failed += 1
            error = type(exc).__name__ + ": " + str(exc)[:250]
            errors.append(source["source_id"] + ": " + error)
            with db.connect(database_path) as connection:
                previous = connection.execute("SELECT failure_count FROM source_ingestion_state WHERE source_id=?",
                                              (source["source_id"],)).fetchone()
                failures = int(previous[0]) + 1 if previous else 1
                delay_hours = min(24 * 7, 2 ** min(failures, 7))
                connection.execute("""INSERT INTO source_ingestion_state(
                    source_id,status,last_attempt_at,next_attempt_at,failure_count,last_error)
                    VALUES(?,?,?,?,?,?)
                    ON CONFLICT(source_id) DO UPDATE SET status='failed',
                    last_attempt_at=excluded.last_attempt_at,next_attempt_at=excluded.next_attempt_at,
                    failure_count=excluded.failure_count,last_error=excluded.last_error""",
                    (source["source_id"], "failed", started,
                     (datetime.now(timezone.utc)+timedelta(hours=delay_hours)).isoformat(),
                     failures, error))
    return {"status": "completed_with_warnings" if failed else "completed",
            "sources_checked": checked, "sources_succeeded": succeeded,
            "sources_failed": failed, "documents_indexable": records,
            "official_syllabus_references_registered": syllabus_refs["references_registered"],
            "errors": errors, "started_at": started}


def source_acquisition_status(database_path: str) -> dict:
    """Return honest, operational coverage for the automatic source pipeline."""
    ensure_source_acquisition_schema(database_path)
    from app.source_document_pipeline import ensure_source_pdf_schema
    ensure_source_pdf_schema(database_path)
    with db.connect(database_path) as connection:
        connection.row_factory = db.Row
        totals = connection.execute("""SELECT COUNT(*) AS documents,
            SUM(CASE WHEN extraction_status='extracted_html' THEN 1 ELSE 0 END) AS extracted_html,
            SUM(CASE WHEN extraction_status='extracted_pdf' THEN 1 ELSE 0 END) AS extracted_pdf,
            SUM(CASE WHEN extraction_status='extracted_pdf' AND rights_status IN ('licensed','public_domain') THEN 1 ELSE 0 END) AS rights_eligible_pdf,
            SUM(CASE WHEN extraction_status='extracted_html' AND rights_status IN ('licensed','public_domain') THEN 1 ELSE 0 END) AS rights_eligible_html,
            SUM(CASE WHEN extraction_status='extracted_html' AND rights_status NOT IN ('licensed','public_domain') THEN 1 ELSE 0 END) AS extracted_link_only_html,
            SUM(CASE WHEN extraction_status='metadata_only' THEN 1 ELSE 0 END) AS metadata_only,
            SUM(CASE WHEN document_kind='pdf_reference' THEN 1 ELSE 0 END) AS pdf_references,
            SUM(CASE WHEN classification_status='auto_classified' THEN 1 ELSE 0 END) AS auto_classified,
            SUM(CASE WHEN classification_status IN ('metadata_only','needs_auto_reprocess','pending') THEN 1 ELSE 0 END) AS awaiting_classification,
            SUM(CASE WHEN classification_status='needs_auto_reprocess' THEN 1 ELSE 0 END) AS low_confidence,
            SUM(CASE WHEN rights_status='link_only' THEN 1 ELSE 0 END) AS link_only
            FROM source_ingestion_documents""").fetchone()
        pdf_pages = int(connection.execute("SELECT COUNT(*) FROM source_document_pages").fetchone()[0])
        pdf_text_pages = int(connection.execute("SELECT COUNT(*) FROM source_document_pages WHERE length(trim(text_content))>0").fetchone()[0])
        pdf_versions = int(connection.execute("SELECT COUNT(*) FROM source_document_file_versions").fetchone()[0])
        classification_attempts = int(connection.execute(
            "SELECT COALESCE(SUM(classification_attempts),0) FROM source_ingestion_documents"
        ).fetchone()[0])
        classification_retries = int(connection.execute(
            "SELECT COUNT(*) FROM source_ingestion_documents WHERE classification_next_attempt_at IS NOT NULL"
        ).fetchone()[0])
        classification_due = int(connection.execute(
            """SELECT COUNT(*) FROM source_ingestion_documents
               WHERE classification_status IN ('metadata_only','needs_auto_reprocess')
                 AND (length(trim(excerpt_text))>=250 OR EXISTS (
                       SELECT 1 FROM source_document_pages p
                       WHERE p.document_id=source_ingestion_documents.id
                         AND length(trim(p.text_content))>=250
                     ))
                 AND (classification_next_attempt_at IS NULL OR classification_next_attempt_at<=?)""",
            (now_iso(),)
        ).fetchone()[0])
        pdf_page_text_waiting = int(connection.execute(
            """SELECT COUNT(DISTINCT d.id) FROM source_ingestion_documents d
               WHERE d.extraction_status='extracted_pdf'
                 AND d.rights_status IN ('licensed','public_domain')
                 AND d.classification_status IN ('metadata_only','needs_auto_reprocess')
                 AND EXISTS (SELECT 1 FROM source_document_pages p
                             WHERE p.document_id=d.id AND length(trim(p.text_content))>=250)"""
        ).fetchone()[0])
        version_count = int(connection.execute(
            "SELECT COUNT(*) FROM source_ingestion_document_versions"
        ).fetchone()[0])
        statuses = {}
        for field in ("extraction_status", "classification_status", "ocr_status", "document_kind"):
            statuses[field] = {
                str(row["value"] or "unknown"): int(row["count"] or 0)
                for row in connection.execute(
                    f"SELECT {field} AS value,COUNT(*) AS count FROM source_ingestion_documents GROUP BY {field}"
                ).fetchall()
            }
        sources = [dict(row) for row in connection.execute("""SELECT s.source_id,s.title,
            s.authority_level,COALESCE(st.status,'pending') AS status,
            st.last_attempt_at,st.last_success_at,st.next_attempt_at,
            COALESCE(st.failure_count,0) AS failure_count,
            COALESCE(st.last_error,'') AS last_error,
            COALESCE(st.documents_seen,0) AS documents_seen
            FROM resource_sources s LEFT JOIN source_ingestion_state st ON st.source_id=s.source_id
            WHERE s.enabled=1 ORDER BY s.authority_level,s.title""").fetchall()]
    return {
        "documents_total": int(totals["documents"] or 0),
        "document_versions_preserved": version_count,
        "extracted_html": int(totals["extracted_html"] or 0),
        "extracted_pdf": int(totals["extracted_pdf"] or 0),
        "rights_eligible_pdf": int(totals["rights_eligible_pdf"] or 0),
        "pdf_pages_total": pdf_pages,
        "pdf_pages_with_text": pdf_text_pages,
        "pdf_file_versions_preserved": pdf_versions,
        "rights_eligible_html": int(totals["rights_eligible_html"] or 0),
        "extracted_link_only_html": int(totals["extracted_link_only_html"] or 0),
        "metadata_only": int(totals["metadata_only"] or 0),
        "pdf_references": int(totals["pdf_references"] or 0),
        "automatically_classified": int(totals["auto_classified"] or 0),
        "awaiting_automatic_classification": int(totals["awaiting_classification"] or 0),
        "low_confidence_queued_for_retry": int(totals["low_confidence"] or 0),
        "classification_attempts_total": classification_attempts,
        "classification_retries_scheduled": classification_retries,
        "classification_records_due": classification_due,
        "pdf_page_documents_waiting_for_classification": pdf_page_text_waiting,
        "link_only_rights_records": int(totals["link_only"] or 0),
        "status_breakdown": statuses,
        "sources": sources,
        "workflow": {
            "discovery": "scheduled_allowlisted_publishers",
            "extraction": "bounded_html_text_and_link_metadata",
            "pdfs": "automatically_downloaded_extracted_and_ocr_processed_only_under_explicit_verified_reuse_policy",
            "classification": "deterministic_taxonomy_then_configured_free_or_local_ai",
            "low_confidence": "queued_for_automatic_reprocessing",
            "candidate_manual_tagging": False,
        },
        "notice": "Publisher HTML may be fetched for discovery and classification, but text is indexed as shared study evidence only when item-level reuse rights are explicitly marked licensed or public_domain. Other HTML and PDF records remain publisher references; a PDF link does not mean its contents were extracted."
    }


async def classify_source_documents_with_ai(database_path: str, limit: int = 500, batch_size: int = 2) -> dict:
    """Classify weak HTML excerpts and rights-cleared extracted PDF pages with free/local AI."""
    from app.source_document_pipeline import ensure_source_pdf_schema
    ensure_source_pdf_schema(database_path)
    taxonomy_path = Path(__file__).resolve().parents[2] / "data" / "catalogs" / "gs_topic_taxonomy.json"
    taxonomy = json.loads(taxonomy_path.read_text(encoding="utf-8"))
    topic_catalog = []
    for domain in taxonomy.get("domains", []):
        topic_catalog.append({"topic_id": domain["id"], "title": domain["name"]})
        for item in domain.get("subtopics", []):
            topic_catalog.append({"topic_id": f"{domain['id']}.{item[0]}", "title": item[1]})
    allowed_ids = {item["topic_id"] for item in topic_catalog}
    with db.connect(database_path) as connection:
        connection.row_factory = db.Row
        # Previous releases retried provider outages without a deterministic
        # fallback. Make only those known provider-failure records immediately
        # eligible now that provider-independent classification is available.
        connection.execute("""UPDATE source_ingestion_documents
            SET classification_next_attempt_at=NULL
            WHERE classification_status IN ('metadata_only','needs_auto_reprocess')
              AND (last_error LIKE 'AIProviderError:%'
                   OR last_error LIKE 'AIProviderNotConfigured:%'
                   OR last_error LIKE '%Automatic classification provider unavailable%')""")
        rows = connection.execute("""SELECT id,source_id,title,publisher,excerpt_text,exam_ids_json,
                classification_attempts,classification_next_attempt_at
            FROM source_ingestion_documents
            WHERE classification_status IN ('metadata_only','needs_auto_reprocess')
              AND (length(trim(excerpt_text))>=250 OR EXISTS (
                    SELECT 1 FROM source_document_pages p
                    WHERE p.document_id=source_ingestion_documents.id
                      AND length(trim(p.text_content))>=250
                  ))
              AND (classification_next_attempt_at IS NULL OR classification_next_attempt_at<=?)
            ORDER BY COALESCE(classification_next_attempt_at,''),fetched_at DESC,id LIMIT ?""",
            (now_iso(), max(1,min(500,limit)))).fetchall()
    if not rows:
        return {"status":"nothing_to_classify","documents_processed":0,"documents_classified":0,"provider_failures":0}
    prepared_rows = []
    with db.connect(database_path) as connection:
        for row in rows:
            item = dict(row)
            excerpt = (item.get("excerpt_text") or "").strip()
            basis = "publisher_html_excerpt"
            if len(excerpt) < 250:
                pages = connection.execute("""SELECT page_number,text_content FROM source_document_pages
                    WHERE document_id=? AND length(trim(text_content))>=80
                    ORDER BY page_number LIMIT 12""", (item["id"],)).fetchall()
                if pages:
                    excerpt = "\\n\\n".join(
                        f"[PDF page {page[0]}] {page[1]}" for page in pages
                    )
                    basis = "rights_cleared_pdf_page_text"
            if len(excerpt) >= 250:
                item["_classification_excerpt"] = excerpt[:12000]
                item["_classification_basis"] = basis
                prepared_rows.append(item)
    rows = prepared_rows
    if not rows:
        return {"status":"nothing_to_classify","documents_processed":0,"documents_classified":0,"provider_failures":0}
    processed = classified = failures = 0
    # Small prompts are more reliable on free-tier hosted inference and local models.
    batch_size = max(1, min(4, int(batch_size)))
    failure_examples: list[dict[str, Any]] = []
    provider_unavailable = False
    for offset in range(0, len(rows), batch_size):
        batch = rows[offset:offset + batch_size]
        input_data = {
            "topic_catalogue": topic_catalog,
            "documents": [{
                "document_id": int(row["id"]), "title": row["title"],
                "publisher": row["publisher"], "exam_ids": json.loads(row["exam_ids_json"] or "[]"),
                "excerpt": row["_classification_excerpt"][:2500],
                "evidence_basis": row["_classification_basis"],
            } for row in batch],
        }
        instructions = (
            "You classify official study-source excerpts for a civil-services preparation platform. "
            "Use only the supplied excerpt and allowed topic catalogue. Choose up to five specific topic IDs. "
            "Do not infer a topic from a publisher name alone. If evidence is weak, return an empty topic_ids list "
            "and confidence below 0.55. Return a JSON object with a classifications array; each item must contain document_id, topic_ids, confidence and rationale. "
            "Never invent topic IDs or write study notes."
        )
        try:
            if provider_unavailable:
                raise AIProviderError("Provider unavailable earlier in this classification run")
            response = await generate_json(instructions=instructions,input_data=input_data,max_output_tokens=1800)
            candidates = response.get("data",{}).get("classifications",[])
            by_id = {int(item["document_id"]):item for item in candidates
                     if isinstance(item,dict) and str(item.get("document_id","")).isdigit()}
            with db.connect(database_path) as connection:
                for row in batch:
                    candidate = by_id.get(int(row["id"]),{})
                    raw_ids = candidate.get("topic_ids",[]) if isinstance(candidate,dict) else []
                    exam_ids = json.loads(row["exam_ids_json"] or "[]")
                    document_allowed = {item for item in allowed_ids
                        if (not item.startswith("ifos.") or any(exam in {"upsc_ifos","uppsc_acf_rfo"} for exam in exam_ids))
                        and (not item.startswith("up.state_specific") or any(exam in {"uppsc_pcs","uppsc_acf_rfo"} for exam in exam_ids))}
                    topics = list(dict.fromkeys(item for item in raw_ids[:5]
                                                if isinstance(item,str) and item in document_allowed))
                    try:
                        confidence = max(0.0,min(1.0,float(candidate.get("confidence",0))))
                    except (TypeError,ValueError):
                        confidence = 0.0
                    classifier_context = {
                        "classifier":"free_local_ai","provider":response.get("provider"),
                        "model":response.get("model"),"confidence":confidence,
                        "rationale":str(candidate.get("rationale",""))[:500],
                        "evidence_basis":row["_classification_basis"],
                        "review_required":False,
                    }
                    if confidence < 0.55 or not topics:
                        # A weak/empty AI result is not the end of the workflow:
                        # attempt the same transparent syllabus crosswalk used when
                        # the provider is unavailable.
                        _, fallback_topics, fallback_confidence = _classify(
                            row["title"], row["_classification_excerpt"],
                            " ".join(str(item) for item in exam_ids)
                        )
                        fallback_topics = [topic for topic in fallback_topics
                                           if topic in document_allowed]
                        if fallback_confidence >= 0.55 and fallback_topics:
                            topics = fallback_topics[:5]
                            confidence = fallback_confidence
                            classifier_context = {
                                "classifier":"deterministic_keyword_fallback",
                                "classifier_version":"source-taxonomy-crosswalk-v2",
                                "fallback_reason":"ai_low_confidence_or_no_valid_topic",
                                "confidence":confidence,
                                "evidence_basis":row["_classification_basis"],
                                "review_required":False,
                                "rationale":"Automatically mapped from explicit syllabus-topic evidence.",
                            }
                        else:
                            topics = []
                    context = classifier_context
                    attempt = int(row["classification_attempts"] or 0) + 1
                    retry_hours = min(24 * 30, 2 ** min(attempt, 10))
                    next_attempt = None if topics else (datetime.now(timezone.utc) + timedelta(hours=retry_hours)).isoformat()
                    connection.execute("""UPDATE source_ingestion_documents
                        SET topic_ids_json=?,classification_confidence=?,classification_status=?,
                            classification_context_json=?,classification_attempts=?,
                            classification_last_attempt_at=?,classification_next_attempt_at=?,last_error=''
                        WHERE id=?""",
                        (json.dumps(topics),confidence,"auto_classified" if topics else "needs_auto_reprocess",
                         json.dumps(context),attempt,now_iso(),next_attempt,int(row["id"])))
                    processed += 1
                    classified += bool(topics)
        except (AIProviderNotConfigured, AIProviderError, ValueError, KeyError, TypeError) as exc:
            if isinstance(exc, (AIProviderNotConfigured, AIProviderError)):
                provider_unavailable = True
            failures += len(batch)
            # AIProviderError is sanitised by ai_provider.py: it contains only provider
            # names and exception classes, never credentials or request content.
            safe_detail = str(exc)[:220] if isinstance(exc, (AIProviderError, AIProviderNotConfigured)) else ""
            safe_error = type(exc).__name__ + (": " + safe_detail if safe_detail else "")
            failure_examples.extend({
                "document_id": int(row["id"]),
                "source_id": str(row["source_id"]),
                "error": safe_error,
            } for row in batch[:3])
            # Provider outages must not stop automatic classification. Apply the
            # deterministic syllabus crosswalk as a transparent fallback; leave
            # genuinely ambiguous records queued for another AI attempt.
            with db.connect(database_path) as connection:
                for row in batch:
                    attempt = int(row["classification_attempts"] or 0) + 1
                    exam_ids = json.loads(row["exam_ids_json"] or "[]")
                    scope = " ".join(str(item) for item in exam_ids)
                    exams, fallback_topics, fallback_confidence = _classify(
                        row["title"], row["_classification_excerpt"], scope
                    )
                    fallback_topics = [topic for topic in fallback_topics if topic in allowed_ids]
                    processed += 1
                    if fallback_confidence >= 0.55 and fallback_topics:
                        context = {
                            "classifier": "deterministic_keyword_fallback",
                            "classifier_version": "source-taxonomy-crosswalk-v2",
                            "fallback_reason": safe_error,
                            "confidence": fallback_confidence,
                            "evidence_basis": row["_classification_basis"],
                            "matched_exam_ids": exams,
                            "review_required": False,
                            "rationale": "Automatically mapped from explicit syllabus-topic evidence; AI provider unavailable.",
                        }
                        connection.execute("""UPDATE source_ingestion_documents
                            SET topic_ids_json=?,classification_confidence=?,
                                classification_status='auto_classified',
                                classification_context_json=?,classification_attempts=?,
                                classification_last_attempt_at=?,classification_next_attempt_at=NULL,
                                last_error=''
                            WHERE id=?""",
                            (json.dumps(fallback_topics[:5]), fallback_confidence,
                             json.dumps(context), attempt, now_iso(), int(row["id"])))
                        classified += 1
                    else:
                        # Retry transient provider failures with a bounded schedule.
                        retry_minutes = min(360, 15 * (2 ** min(attempt - 1, 5)))
                        next_attempt = (datetime.now(timezone.utc) + timedelta(minutes=retry_minutes)).isoformat()
                        connection.execute("""UPDATE source_ingestion_documents
                            SET classification_attempts=?,classification_last_attempt_at=?,
                                classification_next_attempt_at=?,last_error=?
                            WHERE id=?""",
                            (attempt, now_iso(), next_attempt, safe_error[:300], int(row["id"])))
    return {"status":"completed_with_warnings" if failures else "completed",
            "documents_processed":processed,"documents_classified":classified,
            "provider_failures":failures,
            "failure_examples":failure_examples[:8],
            "batch_size":batch_size,
            "low_confidence_queued":max(0,processed-classified),
            "retry_policy":"provider_failures_15m_to_6h_with_deterministic_fallback; low_confidence_exponential_up_to_30d"}
