# DCP — Security and Privacy

DCP profiles are shared documents that may be fetched from arbitrary websites
and enriched with data from external services. This document defines the
security and privacy model that implementations **must** follow. The reference
implementations encode these rules; a conforming implementation must do the same.

## 1. Treat all external data as untrusted

Data retrieved from GitHub, websites, or any remote provider is **untrusted
input**. It must never be executed, trusted, or rendered without processing.
This applies to:

- Profiles discovered from websites.
- GitHub repository descriptions, topics, and metadata.
- Any content that originates outside the author's own authored core data.

## 2. Never include secrets in public profile documents

A `*.dcp.json` file is potentially public. **Secrets must never appear in a DCP
document**, including:

- Access tokens, API keys, passwords, or private keys.
- Credentials embedded in URLs (e.g. `https://user:pass@host/...`).
- Private repository access information.
- Personal data the author has not chosen to publish.

The GitHub integration holds tokens **only in memory** for the lifetime of the
process (typically from an environment variable) and never writes them to a
document. Private repository access requires explicit, separate authorization.

## 3. Validate external URLs

URLs retrieved from or referenced in external data must be validated before use:

- Schemes are restricted to `http`/`https` for resources that are fetched.
- URLs with embedded credentials are rejected.
- URLs are parsed and their hosts validated.

A URL is data, not an instruction: merely having a URL in a profile does not
authorize a consumer to perform arbitrary actions with it.

## 4. Protect against SSRF when fetching remote profiles

Server-Side Request Forgery (SSRF) occurs when a service fetches a URL provided
by (or derived from) untrusted input, potentially reaching internal services or
cloud metadata endpoints. DCP consumers that fetch remote profiles **must**:

1. **Restrict schemes** to `http`/`https`.
2. **Reject credentials** in URLs.
3. **Resolve the hostname** and validate every resolved address.
4. **Allow only globally routable addresses**: reject private
   (`10/8`, `172.16/12`, `192.168/16`), loopback (`127/8`, `::1`), link-local
   (`169.254/16`, including the cloud metadata address `169.254.169.254`),
   multicast, CGNAT (`100.64/10`), and other reserved ranges.
5. **Re-validate every redirect hop** (scheme, credentials, IP ranges) and cap
   the number of redirects.

**DNS-rebinding caveat:** validation resolves the hostname, then the HTTP
request re-resolves it, leaving a small time-of-check/time-of-use window. The
validation above is the strong default; deployments that require a hard guarantee
should additionally enforce **egress filtering** at the network layer so that
requests can only reach approved destinations regardless of resolution.

## 5. Apply request timeouts and response size limits

Every remote request **must** have:

- An explicit **timeout** (default 10 seconds) so a slow or malicious endpoint
  cannot hold a request indefinitely.
- A **response size limit** (default 2 MiB for profiles, 5 MiB for GitHub API
  responses) to bound memory and CPU use. Responses exceeding the limit are
  rejected, not silently truncated.

## 6. Sanitize external content before rendering

Externally-sourced text (descriptions, biographies, topics) may contain
control characters, excessive length, or markup. Before rendering into HTML,
PDF, or any output:

- **Normalize and bound** free text: strip control characters, collapse
  whitespace, and truncate to a sane maximum length.
- **HTML-escape** all externally-sourced strings. Do not attempt to "clean"
  HTML from external sources; escape it so any markup is shown as literal text.
- Renderers **must** apply these transformations to every externally-sourced
  string before output.

The reference implementations provide `sanitize_text`, `sanitize_html`, and
`escape_html` helpers for this purpose.

## 7. Respect user consent and privacy settings

- **Connections are opt-in.** A person appears in `connections` only because
  the profile author explicitly listed them. Connections are never inferred
  automatically.
- **Contact information is optional.** `contact` may be omitted entirely. Its
  presence implies the author consents to it being published.
- **Privacy-sensitive fields** (email, phone, precise location) should be
  included only when the author intends them to be public.
- Consumers should respect the author's stated scope and not repurpose profile
  data for unrelated purposes without consent.

## 8. Avoid exposing private information

- Do not fetch or include data from private repositories without explicit
  authorization.
- Do not enrich a profile with information the author did not provide or
  authorize.
- When synchronizing, prefer public data and retain the author's manual
  choices over inferred data.

## 9. Validation is a security control

Validating a document against the schema and semantic rules is not only a
correctness measure but a security control: it rejects malformed or malicious
structures before they are processed or rendered. Consumers **must** validate
discovered and imported documents before use. See
[`validation.md`](validation.md).

## 10. Summary of mandatory controls

| Control | Requirement |
| ------- | ----------- |
| No secrets in documents | Never store tokens/passwords in `*.dcp.json`. |
| URL validation | Restrict schemes; reject credentials; validate hosts. |
| SSRF protection | Resolve + allow only globally routable IPs; validate redirects. |
| Timeouts & size limits | Every request has a timeout and response cap. |
| Output sanitization | Normalize/escape external text before rendering. |
| Untrusted input | External data is never executed or trusted. |
| Consent | Connections/contact are opt-in; respect privacy scope. |
| Validation | Validate all documents before processing/rendering. |
