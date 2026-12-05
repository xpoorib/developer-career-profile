"""Tests for GitHub integration using an injected transport (no network)."""

from __future__ import annotations

import unittest
from unittest.mock import patch
from urllib.parse import urlparse

from dcp import (
    DcpGithubNotFoundError,
    DcpGithubRateLimitError,
    GitHubClient,
    apply_sync,
    sync_document,
)
from helpers import FakeResponse

USER = {"login": "octocat", "name": "The Octocat", "html_url": "https://github.com/octocat"}

REPOS = [
    {
        "full_name": "octocat/alpha",
        "name": "alpha",
        "description": "Alpha project",
        "html_url": "https://github.com/octocat/alpha",
        "homepage": "https://alpha.example.com",
        "language": "Go",
        "topics": ["cli", "go"],
        "stargazers_count": 42,
        "forks_count": 5,
        "open_issues_count": 1,
        "updated_at": "2026-11-20T00:00:00Z",
        "url": "https://api.github.com/repos/octocat/alpha",
    },
    {
        "full_name": "octocat/beta",
        "name": "beta",
        "description": None,
        "html_url": "https://github.com/octocat/beta",
        "homepage": None,
        "language": "Python",
        "topics": [],
        "stargazers_count": 7,
        "forks_count": 0,
        "open_issues_count": 0,
        "updated_at": "2026-11-19T00:00:00Z",
        "url": "https://api.github.com/repos/octocat/beta",
    },
]


class FakeGitHubTransport:
    """Routes fake GitHub API responses by URL path."""

    def __init__(self, users=None, repos=None, missing=None):
        self.users = users or {}
        self.repos = repos or []
        self.missing = set(missing or [])
        self.calls = []
        self.rate_limited = False

    def __call__(self, url, headers=None, timeout=None, max_bytes=None, allow_redirects=True):
        self.calls.append(url)
        if self.rate_limited:
            return FakeResponse(
                403,
                {"message": "API rate limit exceeded"},
                {"x-ratelimit-remaining": "0", "x-ratelimit-reset": "9999999999"},
                url=url,
            )
        path = urlparse(url).path
        if path.startswith("/users/") and path.endswith("/repos"):
            username = path.split("/")[2]
            filtered = [r for r in self.repos if r["full_name"].startswith(username + "/")]
            return FakeResponse(200, filtered, {"etag": "W/repos"}, url=url)
        if path.startswith("/users/"):
            username = path.split("/")[2]
            return FakeResponse(200, self.users.get(username, {"login": username}), {"etag": "W/user"}, url=url)
        if path.startswith("/repos/"):
            full_name = path[len("/repos/"):]
            for r in self.repos:
                if r["full_name"] == full_name:
                    return FakeResponse(200, r, {"etag": "W/repo"}, url=url)
            if full_name in self.missing:
                return FakeResponse(404, {"message": "Not Found"}, url=url)
            return FakeResponse(404, {"message": "Not Found"}, url=url)
        return FakeResponse(404, {"message": "Not Found"}, url=url)


class GitHubClientTests(unittest.TestCase):
    def _client(self, transport):
        client = GitHubClient(cache=None)
        return client

    def test_get_user(self):
        transport = FakeGitHubTransport(users={"octocat": USER})
        with patch("dcp.github.http_get", transport):
            data = GitHubClient(cache=None).get_user("octocat")
        self.assertEqual(data["login"], "octocat")

    def test_list_public_repos(self):
        transport = FakeGitHubTransport(repos=REPOS)
        with patch("dcp.github.http_get", transport):
            repos = GitHubClient(cache=None).list_public_repos("octocat")
        self.assertEqual(len(repos), 2)

    def test_get_repo_not_found(self):
        transport = FakeGitHubTransport(repos=REPOS, missing=["octocat/ghost"])
        with patch("dcp.github.http_get", transport):
            with self.assertRaises(DcpGithubNotFoundError):
                GitHubClient(cache=None).get_repo("octocat/ghost")

    def test_rate_limit_raises(self):
        transport = FakeGitHubTransport(repos=REPOS)
        transport.rate_limited = True
        with patch("dcp.github.http_get", transport):
            with self.assertRaises(DcpGithubRateLimitError):
                GitHubClient(cache=None).get_user("octocat")


class SyncTests(unittest.TestCase):
    def test_sync_projects_maps_selected_repos(self):
        transport = FakeGitHubTransport(repos=REPOS)
        with patch("dcp.github.http_get", transport):
            projects, report = GitHubClient(cache=None).sync_projects("octocat", ["octocat/alpha"])
        self.assertEqual(report.synced, ["octocat/alpha"])
        self.assertEqual(len(projects), 1)
        p = projects[0]
        self.assertEqual(p["id"], "octocat/alpha")
        self.assertEqual(p["name"], "alpha")
        self.assertEqual(p["repository"]["provider"], "github")
        self.assertEqual(p["linkedData"]["provider"], "github")
        self.assertEqual(p["linkedData"]["status"], "synced")
        self.assertEqual(p["metrics"]["stars"], 42)
        self.assertEqual(p["demo"], "https://alpha.example.com")
        self.assertIn("Go", p["technologies"])

    def test_sync_projects_missing_repo_recorded(self):
        transport = FakeGitHubTransport(repos=REPOS, missing=["octocat/ghost"])
        with patch("dcp.github.http_get", transport):
            projects, report = GitHubClient(cache=None).sync_projects("octocat", ["octocat/ghost"])
        self.assertEqual(report.missing, ["octocat/ghost"])
        self.assertEqual(projects, [])

    def test_sync_only_includes_selected(self):
        transport = FakeGitHubTransport(repos=REPOS)
        with patch("dcp.github.http_get", transport):
            projects, report = GitHubClient(cache=None).sync_projects("octocat", ["octocat/beta"])
        self.assertEqual([p["id"] for p in projects], ["octocat/beta"])

    def test_apply_sync_preserves_manual_fields(self):
        doc = {
            "format": "dcp",
            "version": "1.0.0",
            "profile": {"name": "A"},
            "skills": [],
            "projects": [{
                "id": "octocat/alpha",
                "name": "My Custom Alpha Name",
                "description": "Manually written description",
                "role": "owner",
                "featured": True,
                "repository": {"url": "https://github.com/octocat/alpha", "provider": "github"},
            }],
            "experience": [],
            "education": [],
            "connections": [],
        }
        synced = {
            "id": "octocat/alpha",
            "name": "alpha",
            "description": "GitHub description",
            "repository": {"url": "https://github.com/octocat/alpha", "provider": "github", "id": "octocat/alpha"},
            "metrics": {"stars": 42},
            "linkedData": {"provider": "github", "retrievedAt": "2026-12-01T00:00:00Z", "status": "synced"},
        }
        updated = apply_sync(doc, [synced])
        project = updated["projects"][0]
        self.assertEqual(project["name"], "My Custom Alpha Name")
        self.assertEqual(project["description"], "Manually written description")
        self.assertEqual(project["role"], "owner")
        self.assertTrue(project["featured"])
        self.assertEqual(project["linkedData"]["status"], "synced")
        self.assertEqual(project["metrics"]["stars"], 42)

    def test_apply_sync_adds_new_project(self):
        doc = {
            "format": "dcp", "version": "1.0.0",
            "profile": {"name": "A"}, "skills": [], "projects": [],
            "experience": [], "education": [], "connections": [],
        }
        synced = {"id": "octocat/beta", "name": "beta", "linkedData": {"provider": "github", "retrievedAt": "x", "status": "synced"}}
        updated = apply_sync(doc, [synced])
        self.assertEqual(len(updated["projects"]), 1)
        self.assertEqual(updated["projects"][0]["id"], "octocat/beta")

    def test_sync_document_does_not_store_token(self):
        doc = {
            "format": "dcp", "version": "1.0.0",
            "profile": {"name": "A"}, "skills": [], "projects": [],
            "experience": [], "education": [], "connections": [],
        }
        transport = FakeGitHubTransport(repos=REPOS)
        with patch("dcp.github.http_get", transport):
            updated, report = sync_document(doc, "octocat", ["octocat/alpha"], client=GitHubClient(cache=None, token="ghp_SECRET"))
        serialized = repr(updated)
        self.assertNotIn("ghp_SECRET", serialized)
        self.assertEqual(report.synced, ["octocat/alpha"])


if __name__ == "__main__":
    unittest.main()
