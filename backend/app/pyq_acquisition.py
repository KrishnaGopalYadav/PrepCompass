"""Safe acquisition primitives for official PYQ PDFs.

Discovery and verification are separate from storage. This module never bypasses
rights policy: callers must explicitly approve storage rights before persisting bytes.
"""
from __future__ import annotations

import hashlib
from html import unescape as html_unescape
import re
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import httpx

MAX_DOWNLOAD_BYTES = 15 * 1024 * 1024
MAX_REDIRECTS = 5

# Deliberately narrow allowlist: only official exam-authority hosts.
SOURCE_HOSTS = {
    "upsc-pyq-current": {"upsc.gov.in", "www.upsc.gov.in"},
    "upsc-pyq-archive": {"upsc.gov.in", "www.upsc.gov.in"},
    "upsc-exam-details": {"upsc.gov.in", "www.upsc.gov.in"},
    "uppsc-pyq": {"uppsc.up.nic.in", "uppsc.pariksha.nic.in"},
}


class AcquisitionError(ValueError):
    """An official source could not be safely discovered or downloaded."""


def validate_official_url(source_id: str, url: str) -> str:
    allowed = SOURCE_HOSTS.get(source_id)
    if not allowed:
        raise AcquisitionError("Source is not enabled for automated official-paper acquisition")
    parsed = urlparse(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname not in allowed
        or parsed.username
        or parsed.password
        or parsed.port not in (None, 443)
    ):
        raise AcquisitionError("URL must use HTTPS on the selected official source host")
    return url


class _LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        keys = ("href", "data-href", "data-url", "data-file-url") if tag.lower() == "a" else ("data-href", "data-url", "data-file-url")
        for key in keys:
            value = attributes.get(key)
            if value:
                self.links.append(value)
        onclick = attributes.get("onclick", "")
        if onclick:
            self.links.extend(re.findall(r"""["']([^"']+\.pdf(?:\?[^"']*)?)["']""", onclick, re.IGNORECASE))


def discover_pdf_links(source_id: str, page_url: str, html: str) -> list[str]:
    """Extract unique official-host PDF links; do not infer paper metadata."""
    validate_official_url(source_id, page_url)
    parser = _LinkParser()
    parser.feed(html)
    # Official portals may place PDF URLs in Drupal accordion data or inline JSON.
    embedded = re.findall(
        r"""(?:(?:https?:)?//[^\s"'<>]+|/[^\s"'<>]*)\.pdf(?:\?[^\s"'<>]*)?""",
        html.replace(r"\\/", "/"),
        re.IGNORECASE,
    )
    raw_links = [*parser.links, *embedded]
    found = []
    seen = set()
    for href in raw_links:
        candidate = urljoin(page_url, html_unescape(href.strip()).replace(r"\/", "/"))
        if not candidate.lower().split("?", 1)[0].endswith(".pdf"):
            continue
        try:
            validate_official_url(source_id, candidate)
        except AcquisitionError:
            continue
        if candidate not in seen:
            seen.add(candidate)
            found.append(candidate)
    return found



class _DetailedLinkParser(HTMLParser):
    """Extract anchor labels alongside hrefs so paper metadata can be inferred."""
    def __init__(self):
        super().__init__()
        self.records = []
        self._hrefs = []
        self._text = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() != "a":
            return
        attributes = dict(attrs)
        self._hrefs = [attributes.get(key) for key in ("href", "data-href", "data-url", "data-file-url") if attributes.get(key)]
        self._text = []

    def handle_data(self, data):
        if self._hrefs:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self._hrefs:
            label = re.sub(r"\\s+", " ", " ".join(self._text)).strip()
            self.records.extend({"href": href, "label": label} for href in self._hrefs)
            self._hrefs = []
            self._text = []


def discover_pdf_link_details(source_id: str, page_url: str, html: str) -> list[dict]:
    """Return unique official PDF URLs and their visible anchor labels."""
    validate_official_url(source_id, page_url)
    parser = _DetailedLinkParser()
    parser.feed(html)
    embedded = re.findall(
        r"""(?:(?:https?:)?//[^\\s"'<>]+|/[^\\s"'<>]*)\\.pdf(?:\\?[^\\s"'<>]*)?""",
        html.replace(r"\\\\/", "/"),
        re.IGNORECASE,
    )
    records = [*parser.records, *({"href": href, "label": ""} for href in embedded)]
    found = {}
    for record in records:
        candidate = urljoin(page_url, html_unescape(record["href"].strip()).replace(r"\\/", "/"))
        if not candidate.lower().split("?", 1)[0].endswith(".pdf"):
            continue
        try:
            validate_official_url(source_id, candidate)
        except AcquisitionError:
            continue
        label = record["label"]
        if candidate not in found or (label and len(label) > len(found[candidate])):
            found[candidate] = label
    return [{"url": url, "label": label} for url, label in found.items()]


def download_official_pdf(source_id: str, url: str, *, timeout: float = 20.0) -> dict:
    """Fetch a bounded PDF without following redirects outside the official allowlist."""
    current = validate_official_url(source_id, url)
    chunks = []
    total = 0
    headers = {}
    with httpx.Client(timeout=timeout, follow_redirects=False, headers={"User-Agent": "PrepCompass-PYQ-Acquisition/1.0"}) as client:
        for redirect_count in range(MAX_REDIRECTS + 1):
            with client.stream("GET", current) as response:
                if response.status_code in {301, 302, 303, 307, 308}:
                    location = response.headers.get("location")
                    if not location or redirect_count >= MAX_REDIRECTS:
                        raise AcquisitionError("Official source returned an invalid or excessive redirect chain")
                    current = validate_official_url(source_id, urljoin(current, location))
                    continue
                if response.status_code != 200:
                    raise AcquisitionError(f"Official source returned HTTP {response.status_code}")
                content_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                if content_type not in {"application/pdf", "application/octet-stream", "binary/octet-stream"}:
                    raise AcquisitionError("Official source response is not identified as a PDF")
                declared = response.headers.get("content-length")
                if declared and int(declared) > MAX_DOWNLOAD_BYTES:
                    raise AcquisitionError("Official PDF exceeds the 15 MB acquisition limit")
                for chunk in response.iter_bytes():
                    total += len(chunk)
                    if total > MAX_DOWNLOAD_BYTES:
                        raise AcquisitionError("Official PDF exceeds the 15 MB acquisition limit")
                    chunks.append(chunk)
                headers = {"content_type": content_type, "content_length": total}
                break
        else:
            raise AcquisitionError("Unable to resolve official PDF")
    raw = b"".join(chunks)
    if len(raw) < 8 or not raw.startswith(b"%PDF-"):
        raise AcquisitionError("Official source did not return a valid PDF payload")
    return {
        "bytes": raw,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "final_url": current,
        "content_type": headers["content_type"],
        "content_length": headers["content_length"],
        "verification_status": "downloaded_unreviewed",
        "notice": "Download integrity is verified; paper identity, completeness and storage rights still require review.",
    }
