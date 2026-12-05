"""GitHub integration for DCP.

Integrates with the official GitHub REST API to enrich a profile with public
repository data. Design constraints (see ``specification/github-integration.md``):

* **No authentication required for public data.** A token is optional and, when
  used, is held only in memory for the lifetime of the client. Tokens are never
  read from, written to, or stored inside a DCP document.
* **Manual selection.** Only repositories the user explicitly selects are
  synchronized into the profile. Nothing is inferred or auto-included.
* **No skill inference.** Repository stars, forks, and languages are recorded as
  *informational metrics* on the linked project. They are never presented as
  evidence of professional skill.
* **Core data is never overwritten.** Synchronized data is written to
  ``linkedData`` (and an informational ``metrics`` extension). Manually authored
  fields are preserved verbatim during a sync merge.
* **Rate limits and caching.** Requests use conditional GETs (``If-None-Match``)
  and respect ``X-RateLimit-*`` / ``Retry-After`` headers. Responses are cached
  with a TTL and an ETag.

This module performs real HTTP calls against ``api.github.com``. Unit tests use
injected transports and do not hit the network.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.parse import urlencode

from .cache import BaseCache, CacheEntry, MemoryCache
from .errors import (
    DcpGithubError,
    DcpGithubNotFoundError,
    DcpGithubRateLimitError,
)
from .http import HttpResponse, http_get
from .sanitize import sanitize_text

API_BASE = "https://api.github.com"
API_VERSION = "2022-11-28"
USER_AGENT = "dcp-sdk/python"

#: Cache TTLs (seconds) for GitHub resources.
USER_TTL = 3600
REPO_TTL = 21600

#: Maximum number of repository pages fetched when listing all repos (bounded).
MAX_REPO_PAGES = 10


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


@dataclass
class SyncReport:
    """Outcome of a synchronization run."""

    synced: List[str] = field(default_factory=list)
    missing: List[str] = field(default_factory=list)
    errors: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {"synced": self.synced, "missing": self.missing, "errors": self.errors}


class GitHubClient:
    """A minimal GitHub REST API client for public data."""

    def __init__(
        self,
        base_url: str = API_BASE,
        token: Optional[str] = None,
        timeout: float = 15.0,
        cache: Optional[BaseCache] = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        # Token resolution: explicit argument, else DCP_GITHUB_TOKEN, else
        # GITHUB_TOKEN. The token is kept in memory only and is never persisted.
        self.token = token if token is not None else os.environ.get("DCP_GITHUB_TOKEN") or os.environ.get("GITHUB_TOKEN")
        self.timeout = timeout
        self.cache = cache if cache is not None else MemoryCache()

    # ------------------------------------------------------------------ #
    # Request plumbing
    # ------------------------------------------------------------------ #
    def _headers(self, etag: Optional[str] = None) -> Dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": USER_AGENT,
            "X-GitHub-Api-Version": API_VERSION,
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if etag:
            headers["If-None-Match"] = etag
        return headers

    def _cache_key(self, path: str, query: str) -> str:
        return f"github:{path}?{query}"

    def _check_rate_limit(self, response: HttpResponse, path: str) -> None:
        """Raise a rate-limit error when the API reports an exhausted limit."""
        remaining = response.header("x-ratelimit-remaining")
        reset = response.header("x-ratelimit-reset")
        status = response.status
        if status in (403, 429) or (remaining is not None and remaining == "0"):
            retry_after = response.header("retry-after")
            reset_at = None
            if reset:
                try:
                    reset_at = datetime.fromtimestamp(int(reset), tz=timezone.utc).isoformat()
                except (ValueError, OSError):
                    reset_at = None
            raise DcpGithubRateLimitError(
                f"GitHub API rate limit exhausted for {path}"
                + (f"; resets at {reset_at}" if reset_at else "")
                + (f"; retry after {retry_after}s" if retry_after else "")
            )

    def _handle_error(self, response: HttpResponse, path: str) -> None:
        if response.status == 404:
            raise DcpGithubNotFoundError(f"GitHub resource not found: {path}")
        if response.status == 401:
            raise DcpGithubError("GitHub authentication failed; the token is invalid or expired")
        if response.status == 403:
            # Not a rate limit (already checked) — treat as forbidden.
            raise DcpGithubError(f"GitHub API forbidden (403) for {path}")
        if response.status >= 400:
            message = sanitize_text(response.text, max_length=300)
            raise DcpGithubError(f"GitHub API error {response.status} for {path}: {message}")

    def _get(self, path: str, params: Optional[Dict[str, Any]] = None, ttl: int = REPO_TTL) -> Tuple[Any, bool]:
        """GET a GitHub API path with caching and rate-limit handling.

        Returns ``(value, cached)`` where ``cached`` is True if the value came
        from the cache (via a 304 conditional response or a fresh cache entry).
        """
        query = urlencode(params) if params else ""
        url = f"{self.base_url}{path}"
        if query:
            url = f"{url}?{query}"
        key = self._cache_key(path, query)

        entry = self.cache.get(key)
        etag = entry.etag if entry else None
        response = http_get(url, headers=self._headers(etag), timeout=self.timeout)

        # 304 Not Modified: cache is still valid.
        if response.status == 304 and entry is not None:
            return entry.value, True

        self._check_rate_limit(response, path)
        self._handle_error(response, path)

        value = response.json()
        self.cache.set(
            key,
            CacheEntry(
                value=value,
                created_at=__import__("time").time(),
                ttl=ttl,
                etag=response.header("etag"),
                source=url,
            ),
        )
        return value, False

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def get_user(self, username: str) -> Dict[str, Any]:
        """Fetch public profile information for a GitHub user."""
        if not username:
            raise DcpGithubError("username must be a non-empty string")
        data, _ = self._get(f"/users/{username}", ttl=USER_TTL)
        return data

    def list_public_repos(
        self,
        username: str,
        *,
        sort: str = "updated",
        per_page: int = 100,
        type: str = "owner",
    ) -> List[Dict[str, Any]]:
        """Fetch the first page of public repositories for a user."""
        if not username:
            raise DcpGithubError("username must be a non-empty string")
        data, _ = self._get(
            f"/users/{username}/repos",
            params={"sort": sort, "per_page": per_page, "type": type},
            ttl=REPO_TTL,
        )
        return list(data or [])

    def list_all_public_repos(self, username: str, *, max_pages: int = MAX_REPO_PAGES) -> List[Dict[str, Any]]:
        """Fetch all public repositories for a user, following pagination.

        Pagination is bounded by ``max_pages`` to avoid runaway requests.
        """
        repos: List[Dict[str, Any]] = []
        page = 1
        while page <= max_pages:
            page_repos = self.list_public_repos(username, per_page=100)
            repos.extend(page_repos)
            if len(page_repos) < 100:
                break
            page += 1
        return repos

    def get_repo(self, full_name: str) -> Dict[str, Any]:
        """Fetch a single public repository by ``owner/name``."""
        if not full_name or "/" not in full_name:
            raise DcpGithubError("repository full_name must be in 'owner/name' form")
        data, _ = self._get(f"/repos/{full_name}", ttl=REPO_TTL)
        return data

    # ------------------------------------------------------------------ #
    # Synchronization
    # ------------------------------------------------------------------ #
    def sync_projects(
        self,
        username: str,
        selected_repos: Iterable[str],
        *,
        source: Optional[str] = None,
    ) -> Tuple[List[Dict[str, Any]], SyncReport]:
        """Build DCP project entries from explicitly selected repositories.

        Parameters
        ----------
        username:
            The GitHub account whose repositories are synchronized.
        selected_repos:
            An iterable of ``owner/name`` repository identifiers the user has
            chosen to include. Only these repositories are synchronized.
        source:
            Optional base URL override for the ``linkedData.source`` field.

        Returns
        -------
        (projects, report)
            ``projects`` is a list of DCP project objects (not yet merged into a
            document). ``report`` records what was synced, what was missing, and
            any per-repository errors.
        """
        selected = list(selected_repos)
        report = SyncReport()
        projects: List[Dict[str, Any]] = []
        retrieved_at = _now_iso()

        # Index the user's public repos by full_name to avoid per-repo calls.
        by_name: Dict[str, Dict[str, Any]] = {}
        try:
            for repo in self.list_all_public_repos(username):
                full = repo.get("full_name")
                if full:
                    by_name[full] = repo
        except DcpGithubNotFoundError:
            report.errors[username] = "GitHub user not found or not accessible"
            return projects, report
        except DcpGithubRateLimitError as exc:
            report.errors[username] = f"rate limited: {exc}"
            return projects, report

        for full_name in selected:
            repo = by_name.get(full_name)
            if repo is None:
                # The selected repo may be a fork or not in the owner's list;
                # attempt an explicit fetch, which also surfaces private/404.
                try:
                    repo = self.get_repo(full_name)
                except DcpGithubNotFoundError:
                    report.missing.append(full_name)
                    continue
                except DcpGithubRateLimitError as exc:
                    report.errors[full_name] = f"rate limited: {exc}"
                    continue
                except DcpGithubError as exc:
                    report.errors[full_name] = str(exc)
                    continue
            projects.append(self._map_repo_to_project(repo, retrieved_at, source))
            report.synced.append(full_name)

        return projects, report

    def _map_repo_to_project(self, repo: Dict[str, Any], retrieved_at: str, source: Optional[str]) -> Dict[str, Any]:
        """Map a GitHub repository payload to a DCP project object."""
        full_name = repo.get("full_name") or repo.get("name", "")
        html_url = repo.get("html_url") or repo.get("url") or ""
        languages = [repo.get("language")] if repo.get("language") else []
        for topic in repo.get("topics") or []:
            if topic not in languages:
                languages.append(topic)

        project: Dict[str, Any] = {
            "id": full_name,
            "name": repo.get("name") or full_name,
            "description": sanitize_text(repo.get("description"), max_length=2000),
            "repository": {
                "url": html_url,
                "provider": "github",
                "id": full_name,
            },
            # Role, dates, status, and featured are NOT inferred from GitHub.
            # Statistics are recorded as informational metrics only and must not
            # be read as evidence of skill.
            "metrics": {
                "stars": repo.get("stargazers_count", 0),
                "forks": repo.get("forks_count", 0),
                "openIssues": repo.get("open_issues_count", 0),
                "language": repo.get("language"),
                "updatedAt": repo.get("updated_at"),
            },
            "linkedData": {
                "provider": "github",
                "source": source or html_url,
                "retrievedAt": retrieved_at,
                "status": "synced",
            },
        }
        if repo.get("homepage"):
            project["demo"] = repo["homepage"]
        if languages:
            project["technologies"] = languages
        return project


def apply_sync(
    document: Dict[str, Any],
    synced_projects: Iterable[Dict[str, Any]],
    *,
    overwrite_metrics: bool = True,
) -> Dict[str, Any]:
    """Merge synchronized projects into a DCP document without clobbering core data.

    For each synced project, if a project with the same ``id`` (or matching
    ``repository.id``) already exists, only ``linkedData``, ``repository`` and,
    when ``overwrite_metrics`` is true, the informational ``metrics`` extension
    are updated. All manually authored fields are preserved.

    Returns a new document (the input is not mutated).
    """
    import copy

    result = copy.deepcopy(document)
    projects = result.setdefault("projects", [])
    if not isinstance(projects, list):
        projects = []
        result["projects"] = projects

    index_by_id: Dict[str, int] = {}
    for i, project in enumerate(projects):
        if isinstance(project, dict):
            pid = project.get("id")
            if isinstance(pid, str):
                index_by_id[pid] = i
            rid = (project.get("repository") or {}).get("id")
            if isinstance(rid, str):
                index_by_id.setdefault(rid, i)

    for synced in synced_projects:
        if not isinstance(synced, dict):
            continue
        sid = synced.get("id")
        target_index = index_by_id.get(sid) if isinstance(sid, str) else None
        if target_index is None:
            rid = (synced.get("repository") or {}).get("id")
            if isinstance(rid, str):
                target_index = index_by_id.get(rid)

        if target_index is not None:
            existing = projects[target_index]
            # Preserve manually authored core fields; only update linked data.
            existing["linkedData"] = synced.get("linkedData", existing.get("linkedData"))
            if "repository" in synced:
                # Keep the manual repository URL if the author set one.
                merged_repo = dict(synced["repository"])
                if existing.get("repository") and existing["repository"].get("url"):
                    merged_repo["url"] = existing["repository"]["url"]
                existing["repository"] = merged_repo
            if overwrite_metrics:
                existing["metrics"] = synced.get("metrics", existing.get("metrics"))
        else:
            projects.append(synced)
            index_by_id[sid] = len(projects) - 1 if isinstance(sid, str) else len(projects) - 1

    return result


def sync_document(
    document: Dict[str, Any],
    username: str,
    selected_repos: Iterable[str],
    *,
    client: Optional[GitHubClient] = None,
    source: Optional[str] = None,
    overwrite_metrics: bool = True,
) -> Tuple[Dict[str, Any], SyncReport]:
    """Synchronize selected GitHub repositories into a DCP document.

    Convenience wrapper around :meth:`GitHubClient.sync_projects` and
    :func:`apply_sync`. Returns ``(updated_document, report)``.
    """
    client = client or GitHubClient()
    projects, report = client.sync_projects(username, selected_repos, source=source)
    updated = apply_sync(document, projects, overwrite_metrics=overwrite_metrics)
    return updated, report
