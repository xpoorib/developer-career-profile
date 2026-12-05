# DCP — Website Integration

This document defines the standard **discovery endpoint** and the rules for
retrieving a DCP profile from a website. It enables any website to publish a
DCP-compatible profile and any tool to discover and consume it.

The reference implementations are
[`sdk/python/dcp/discovery.py`](../sdk/python/dcp/discovery.py) and
[`sdk/javascript/src/discovery.js`](../sdk/javascript/src/discovery.js).

## 1. The discovery endpoint

Websites supporting DCP publish a compatible profile document at:

```
https://example.com/.well-known/dcp.json
```

This follows the established `/.well-known/` convention (used by OAuth, OIDC,
and other standards) for well-known resource discovery. The document at this
location is a standard `*.dcp.json` document and must conform to the DCP schema
and validation rules.

## 2. Discovery resolution order

Given an ordinary website URL, a DCP consumer discovers the profile in this
order:

1. **Well-known endpoint:** `https://host/.well-known/dcp.json`
2. **Conventional path:** `https://host/dcp.json`
3. **HTML pointer on the site root:** fetch the site root and look for:
   - `<link rel="dcp" href="https://.../profile.dcp.json">`, or
   - `<meta name="dcp" content="https://.../profile.dcp.json">`

   The `href`/`content` value is resolved relative to the site root, then
   fetched as a direct DCP document.

If the provided URL **already points at a DCP document** — its path contains
`.well-known/dcp.json`, ends with `.dcp.json`, or ends with `/dcp.json` — it is
fetched directly with no fallback probing.

This order means ordinary websites that do **not** implement the well-known
endpoint can still be discovered via the conventional path or an HTML pointer,
satisfying the requirement to support ordinary website URLs.

## 3. URL validation

Before any request, the target URL is validated:

- **Scheme:** only `http` and `https` are allowed. All other schemes are
  rejected.
- **Credentials:** URLs containing a username or password are rejected.
- **Host:** must be present and resolvable.
- **SSRF protection:** the host is resolved and every resolved address must be a
  **globally routable** IP. Private, loopback, link-local (including cloud
  metadata at `169.254.169.254`), multicast, and reserved ranges are rejected.
  See [`security.md`](security.md) for the full rationale and the DNS-rebinding
  caveat.

## 4. Data retrieval

A retrieval request:

- Uses `GET`.
- Sends `Accept: application/dcp+json, application/json`.
- Respects an explicit **timeout** (default 10 seconds) and a **response size
  limit** (default 2 MiB) to bound resource use.
- Follows redirects, but **re-validates each hop** (scheme, credentials, SSRF)
  and caps the number of redirects (default 5).
- Verifies the `Content-Type`: JSON-ish content types are accepted; a clearly
  non-JSON content type (e.g. `text/html`) for a document URL is rejected.
- Parses the body as JSON; malformed JSON raises a syntax error.

## 5. Cache behavior

Discovered documents are cached to reduce repeated network requests:

- The cache key is the **source URL** of the document.
- A default TTL of **24 hours** is applied, **honoring** the server's
  `Cache-Control: max-age` when present.
- Conditional requests use the stored `ETag` (`If-None-Match`). A `304 Not
  Modified` response confirms the cache is current.
- Both in-memory and filesystem caches are supported.
- Caching is **per-consumer**; it does not imply any central cache or authority.

## 6. Error handling

| Condition | Behavior |
| --------- | -------- |
| No document found (404/410 at all candidates, or no HTML pointer) | Raise a **not-found** error. |
| URL fails validation / SSRF checks | Raise a **security** error (fail closed); do not fall through to other candidates. |
| Network failure / timeout / oversized response | Raise a **fetch** error. |
| Unexpected HTTP status (other 4xx/5xx) | Record the error; continue probing candidates; if all fail, surface a not-found error wrapping the last error. |
| Malformed JSON | Raise a **syntax** error. |
| Document fails DCP validation | Raise a **validation** error (by default); surfaced rather than silently falling through, so authors learn their published profile is invalid. |

A document that is found but invalid is **not** silently discarded — the error
is surfaced so the problem can be fixed.

## 7. Source attribution and data freshness

Discovery returns the document together with **provenance** that is kept
separate from the document itself:

- `source` — the URL the document was retrieved from.
- `retrievedAt` — ISO 8601 timestamp of retrieval.
- `etag` — the entity tag (for cache revalidation).
- `cacheTtlSeconds` — the effective cache lifetime.
- `cached` — whether the value came from the cache.
- `valid` — the validation result.

**Source attribution is not written into the author's document.** The author's
`linkedData` reflects the author's own synchronization decisions; a consumer's
provenance is the consumer's local record. This avoids consumers mutating or
overwriting the author's data.

**Data freshness** is governed by the cache TTL and ETag revalidation. A
consumer that wants fresher data can bypass the cache or reduce the TTL; the
standard does not mandate a central freshness authority.

## 8. Publishing a DCP document on a website

To publish a DCP profile at `https://example.com`:

1. Author a valid `*.dcp.json` document.
2. Validate it with a DCP validator.
3. Serve it at `https://example.com/.well-known/dcp.json` with a JSON content
   type.
4. (Optional) Include `<link rel="dcp" href="https://example.com/.well-known/dcp.json">`
   in the site's HTML for discoverability via the HTML-pointer fallback.
5. (Optional) Send `Cache-Control: max-age=...` and an `ETag` to help consumers
   cache efficiently.

The document must remain valid under the DCP schema; re-validate after changes.
