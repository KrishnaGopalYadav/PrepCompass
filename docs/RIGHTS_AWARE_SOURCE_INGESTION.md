# Rights-aware official source text and PDF ingestion

## Default safety behaviour

PrepCompass discovers publisher pages and PDF references but **does not index or
download content merely because it is hosted by a government department**. Copyright
and reuse terms differ by publisher and document. Without an explicit operator-verified
policy, the document remains `link_only`; its URL and metadata are retained, but its
text is not ingested into shared RAG. The same policy gates HTML excerpt indexing and
PDF content acquisition.

The background pipeline indexes acquired HTML text and automatically downloads,
extracts, OCR-processes, versions and indexes PDFs only when all of these conditions hold:

- The source has a registered publisher landing host and the PDF is on that exact host.
- Publisher `robots.txt` permits the URL.
- The PDF URL matches an explicitly configured document URL prefix for that source.
- The configured policy includes an explicit `licensed` or `public_domain` status,
  a documented rights basis and an HTTPS evidence URL.
- The response is a valid PDF within the 15 MB and 500-page processing limits.

No licence is inferred from government ownership, page title, or URL. The policy is an
operator assertion that the cited terms have been checked for that exact document set.

## Configuration

Set `PREPCOMPASS_SOURCE_REUSE_POLICY_JSON` in `backend/.env` (or the environment used
by the worker). Example structure only; replace the sample basis, URL and prefix with
terms that have actually been verified. Do not copy this example as a blanket grant.

```json
{
  "source-id": {
    "rights_status": "licensed",
    "rights_basis": "Operator-verified licence clause and permitted reuse scope",
    "license_url": "https://publisher.example/terms",
    "document_url_prefixes": [
      "https://publisher.example/open-publications/"
    ]
  }
}
```

Use `public_domain` only when public-domain status has been established. Each prefix
must use HTTPS and the registered publisher host. Unmatched documents remain link-only.
Removing a policy entry revokes PrepCompass-managed reuse: stored PDF bytes, extracted
pages and file-version records are purged, and the next RAG refresh removes their
shared knowledge chunks.

## Automatic processing

- The worker checks eligible PDF references at the configured
  `SOURCE_PDF_ACQUISITION_SECONDS` interval (default six hours).
- Downloads are bounded, same-host, redirect-limited and robots-aware.
- Text is extracted page by page; OCR is attempted on image/low-text pages when the
  local OCR runtime is available.
- SHA-256 hashes deduplicate unchanged files. Changed files preserve prior file
  versions before replacing page text.
- Failed downloads use exponential retry backoff. Periodic rechecks detect publisher
  updates without redownloading unchanged files every cycle.
- Only licensed/public-domain page text is indexed into RAG, with PDF URL and page
  locator preserved in citations.
- Revoking a policy purges stored bytes and refreshes RAG; no user upload or candidate
  classification is required.

## Operational verification

The Study Materials page reports PDF references, rights-cleared extracted PDFs,
pages with text/OCR, and preserved file versions. The acquisition status endpoint is
`GET /api/materials/acquisition-status`.

A policy should be enabled only after the operator has verified the licence and
document scope. If the terms are unclear, leave the policy unset and use the
publisher-hosted link.
