# DCP — GitHub Integration

DCP integrates with the **official GitHub REST API** to let developers include
public repository data in their profiles. This document defines the integration
model, the data that may be synchronized, the rules for repository selection,
synchronization, caching, and rate-limit handling, and the privacy/security
guarantees.

The reference implementations are
[`sdk/python/dcp/github.py`](../sdk/python/dcp/github.py) and
[`sdk/javascript/src/github.js`](../sdk/javascript/src/github.js).

## 1. Principles

1. **No authentication required for public data.** Public user and repository
   information is accessible without a token. A token is optional and used only
   to raise rate limits or access authorized resources.
2. **Never store credentials in a DCP file.** Tokens and passwords are never
   read from, written to, or stored inside a `*.dcp.json` document. A token is
   held only in memory for the lifetime of the client process (typically from an
   environment variable such as `DCP_GITHUB_TOKEN` or `GITHUB_TOKEN`).
3. **Private repository access requires explicit authorization.** Public
   endpoints are used by default. Accessing private repositories requires the
   user to explicitly authorize a token; this is never done implicitly.
4. **Manual selection.** Only repositories the user explicitly selects are
   synchronized. Nothing is auto-included or inferred.
5. **No skill inference.** Repository stars, forks, and languages are recorded
   as *informational metrics*. They are **not** evidence of professional skill
   and must not be presented as such.
6. **Core data is never overwritten.** Synchronized data is written to
   `linkedData` (and an informational `metrics` extension). Manually authored
   fields are preserved verbatim.
7. **Respect rate limits and cache.** Requests use conditional GETs and honor
   `X-RateLimit-*` and `Retry-After` headers. Responses are cached with a TTL
   and an ETag.

## 2. Data retrieved

From the public GitHub REST API, DCP may retrieve:

- **Public user profile information** — `GET /users/{username}` (login, name,
  bio, followers, etc.).
- **Public repositories** — `GET /users/{username}/repos` (and paginated
  variants).
- **Repository details** — `GET /repos/{owner}/{repo}`, including:
  - Repository description.
  - Primary programming language.
  - `topics`.
  - Stars, forks, and open-issue counts.
  - Last update timestamp.
  - Homepage (used as a best-effort demo URL).

## 3. Repository selection and mapping

### Selection

The user provides the list of repository identifiers (`owner/name` full names)
to include. Only these repositories appear in the profile. The synchronization
process:

1. Lists the user's public repositories and indexes them by `full_name`.
2. For each selected `full_name`, uses the indexed repository if present.
3. If a selected repository is not in the user's public list (for example, a
   fork not owned by the user), attempts a direct `GET /repos/{owner}/{repo}`.
4. A selected repository that returns 404 (not found or private) is recorded as
   **missing** in the sync report and skipped — it is never fabricated.

### Mapping to a DCP project

Each selected repository is mapped to a DCP project object:

```jsonc
{
  "id": "octocat/Hello-World",          // the repo full_name (unique)
  "name": "Hello-World",                // repo name
  "description": "...",                 // sanitized repo description
  "repository": {
    "url": "https://github.com/octocat/Hello-World",
    "provider": "github",
    "id": "octocat/Hello-World"
  },
  "demo": "https://...",                // repo.homepage, if present
  "technologies": ["Go", "cli"],        // primary language + topics
  "metrics": {                          // informational only, not skill evidence
    "stars": 4089,
    "forks": 96,
    "openIssues": 4,
    "language": "Go",
    "updatedAt": "2026-11-28T10:00:00Z"
  },
  "linkedData": {
    "provider": "github",
    "source": "https://github.com/octocat/Hello-World",
    "retrievedAt": "2026-12-05T09:00:00Z",
    "status": "synced"
  }
}
```

**Fields deliberately not inferred:** `role`, `startDate`, `endDate`, `status`,
`featured`, `category`, and `documentation`. GitHub data does not reliably
determine the developer's role on a project or the project's lifecycle. These
fields are left for the author to fill in.

### The `metrics` extension

`metrics` is a **non-standard extension field** (per the
[extension mechanism](data-model.md#8-extension-mechanism)) produced by the
GitHub synchronizer. It records repository statistics for informational
display. Consumers **must not** interpret these statistics as proof of skill.
Because it is an extension, a validator reports it as an extension (not an
error), and other tools may ignore it.

## 4. Synchronization merge rules

When synchronized projects are merged into an existing document
(`apply_sync` / `sync_document`), the following rules apply:

- **New project:** a synced project with no existing matching `id` (or matching
  `repository.id`) is added to `projects`.
- **Existing project (matched by `id` or `repository.id`):**
  - `linkedData` is updated to reflect the latest retrieval.
  - `repository` is updated, **but** a manually authored `repository.url` is
    preserved if the author set one.
  - `metrics` is updated (when `overwrite_metrics` is enabled).
  - **All other fields** (`name`, `description`, `role`, `technologies`,
    `category`, dates, `featured`, etc.) are **preserved unchanged**.

This guarantees external data never silently overwrites manually maintained core
information.

## 5. Caching and rate limits

### Conditional requests (ETag)

The client stores the `ETag` from each response and sends it back as
`If-None-Match` on subsequent requests. A `304 Not Modified` response means the
cached copy is still current; the client uses it without reprocessing.

### Cache TTLs

| Resource | Default TTL |
| -------- | ----------- |
| User profile | 1 hour |
| Repositories | 6 hours |

Cache entries store the value, creation time, TTL, ETag, and source URL. Both an
in-memory cache and a filesystem cache are provided.

### Rate-limit handling

The GitHub API enforces rate limits (60 requests/hour unauthenticated, 5000
requests/hour authenticated). The client:

- Reads `X-RateLimit-Remaining` and `X-RateLimit-Reset` after each request.
- Raises a rate-limit error when `X-RateLimit-Remaining` is `0`, or on HTTP
  `403`/`429`, including the reset time and `Retry-After` in the error.
- Pagination is bounded (default 10 pages / 1000 repositories) to avoid
  runaway request counts.

The profile remains usable when the rate limit is exhausted: previously
synchronized `linkedData` (status `stale` or `synced`) is retained, and the sync
report records the error.

## 6. Error handling

| Condition | Behavior |
| --------- | -------- |
| Network failure / timeout | Raise a GitHub fetch error; profile unchanged. |
| HTTP 404 (user/repo not found or private) | Raise a not-found error; for sync, record the repo as missing. |
| HTTP 401 (bad token) | Raise an authentication error. |
| HTTP 403 with rate-limit headers | Raise a rate-limit error with reset/retry info. |
| HTTP 422 (validation) | Raise a GitHub error with the API message. |
| Other 4xx/5xx | Raise a GitHub error with status and sanitized message. |

All errors are explicit and typed; the synchronization never partially corrupts
the document.

## 7. Security and privacy

See [`security.md`](security.md) for the full security model. In summary for
GitHub specifically:

- Tokens are never persisted in DCP files or logs.
- Private repository access requires explicit authorization; the default public
  flow uses no credentials.
- External repository content is treated as untrusted input; descriptions are
  sanitized before storage/rendering.
- Repository statistics are informational only and are not used to assess skill.
