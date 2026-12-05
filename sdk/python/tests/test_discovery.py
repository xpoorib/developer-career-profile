"""Tests for website discovery and SSRF protection (injected transport)."""

from __future__ import annotations

import json
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dcp import (
    DcpFetchError,
    DcpNotFoundError,
    DcpSecurityError,
    DcpValidationError,
    discover,
    fetch_profile,
)
from dcp.discovery import is_safe_url
from helpers import FakeResponse

VALID_DOC = {
    "format": "dcp",
    "version": "1.0.0",
    "profile": {"name": "Discovered"},
    "skills": [],
    "projects": [],
    "experience": [],
    "education": [],
    "connections": [],
}


class FakeDiscoveryTransport:
    """Routes fake HTTP responses by URL for discovery tests."""

    def __init__(self, routes):
        # routes: list of (predicate, response)
        self.routes = routes
        self.calls = []

    def __call__(self, url, headers=None, timeout=None, max_bytes=None, max_redirects=5):
        self.calls.append(url)
        for predicate, response in self.routes:
            if predicate(url):
                return response
        return FakeResponse(404, {"message": "Not Found"}, url=url)


def _well_known(url):
    return url.endswith("/.well-known/dcp.json")


def _root_dcp(url):
    return url.endswith("/dcp.json") and "/.well-known/" not in url


def _is_root(url):
    return url.rstrip("/").endswith("example.com") or url.rstrip("/") == "https://example.com"


class SsrfTests(unittest.TestCase):
    def test_blocks_loopback(self):
        safe, reason = is_safe_url("http://127.0.0.1/x")
        self.assertFalse(safe)

    def test_blocks_private_range(self):
        for host in ["10.0.0.1", "192.168.1.1", "172.16.0.1", "169.254.169.254", "::1", "fc00::1"]:
            with self.subTest(host=host):
                safe, _ = is_safe_url(f"http://{host}/x")
                self.assertFalse(safe)

    def test_blocks_non_http_scheme(self):
        for scheme in ["ftp", "file", "gopher", "javascript"]:
            with self.subTest(scheme=scheme):
                safe, _ = is_safe_url(f"{scheme}://example.com/x")
                self.assertFalse(safe)

    def test_blocks_credentials(self):
        safe, _ = is_safe_url("https://user:pass@example.com/x")
        self.assertFalse(safe)

    def test_allows_public_ip_literal(self):
        safe, reason = is_safe_url("https://93.184.216.34/x")
        self.assertTrue(safe, reason)

    def test_allows_public_hostname_via_dns(self):
        public = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]
        with patch("dcp.discovery.socket.getaddrinfo", return_value=public):
            safe, reason = is_safe_url("https://example.com/x")
        self.assertTrue(safe, reason)

    def test_blocks_hostname_resolving_to_private(self):
        private = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", 0))]
        with patch("dcp.discovery.socket.getaddrinfo", return_value=private):
            safe, reason = is_safe_url("https://internal.example.com/x")
        self.assertFalse(safe)

    def test_discover_blocks_private_host(self):
        # Real is_safe_url runs (no transport patch) and must reject before any
        # network call, raising DcpSecurityError.
        with self.assertRaises(DcpSecurityError):
            discover("http://127.0.0.1/.well-known/dcp.json")


class DiscoveryResolutionTests(unittest.TestCase):
    def test_well_known_found(self):
        transport = FakeDiscoveryTransport([
            (_well_known, FakeResponse(200, VALID_DOC, {"etag": "W/1"}, url="https://example.com/.well-known/dcp.json")),
        ])
        with patch("dcp.discovery.safe_http_get", transport):
            result = discover("https://example.com")
        self.assertEqual(result.source, "https://example.com/.well-known/dcp.json")
        self.assertFalse(result.cached)
        self.assertTrue(result.document["profile"]["name"] == "Discovered")

    def test_falls_back_to_root_dcp_json(self):
        transport = FakeDiscoveryTransport([
            (_root_dcp, FakeResponse(200, VALID_DOC, url="https://example.com/dcp.json")),
        ])
        with patch("dcp.discovery.safe_http_get", transport):
            result = discover("https://example.com")
        self.assertEqual(result.source, "https://example.com/dcp.json")

    def test_falls_back_to_html_pointer(self):
        html = '<html><head><link rel="dcp" href="/profile.dcp.json"></head></html>'.encode("utf-8")
        transport = FakeDiscoveryTransport([
            (_is_root, FakeResponse(200, html, {"content-type": "text/html"}, url="https://example.com")),
            (lambda u: u.endswith("profile.dcp.json"), FakeResponse(200, VALID_DOC, url="https://example.com/profile.dcp.json")),
        ])
        with patch("dcp.discovery.safe_http_get", transport):
            result = discover("https://example.com")
        self.assertEqual(result.source, "https://example.com/profile.dcp.json")

    def test_not_found_raises(self):
        transport = FakeDiscoveryTransport([])
        with patch("dcp.discovery.safe_http_get", transport):
            with self.assertRaises(DcpNotFoundError):
                discover("https://example.com")

    def test_direct_dcp_url_fetched(self):
        transport = FakeDiscoveryTransport([
            (lambda u: u.endswith(".dcp.json"), FakeResponse(200, VALID_DOC, url="https://example.com/me.dcp.json")),
        ])
        with patch("dcp.discovery.safe_http_get", transport):
            result = discover("https://example.com/me.dcp.json")
        self.assertEqual(result.source, "https://example.com/me.dcp.json")

    def test_invalid_document_raises_validation_error(self):
        bad = {"version": "1.0.0", "profile": {"name": "X"}}  # missing format
        transport = FakeDiscoveryTransport([
            (_well_known, FakeResponse(200, bad, url="https://example.com/.well-known/dcp.json")),
        ])
        with patch("dcp.discovery.safe_http_get", transport):
            with self.assertRaises(DcpValidationError):
                discover("https://example.com")

    def test_fetch_error_surfaced(self):
        transport = FakeDiscoveryTransport([
            (_well_known, FakeResponse(500, "boom", url="https://example.com/.well-known/dcp.json")),
        ])
        with patch("dcp.discovery.safe_http_get", transport):
            with self.assertRaises(DcpNotFoundError):
                discover("https://example.com")


class CachingTests(unittest.TestCase):
    def test_second_fetch_uses_cache(self):
        from dcp.cache import FileCache

        with tempfile.TemporaryDirectory() as d:
            cache = FileCache(Path(d))
            transport = FakeDiscoveryTransport([
                (_well_known, FakeResponse(200, VALID_DOC, {"etag": "W/1"}, url="https://example.com/.well-known/dcp.json")),
            ])
            with patch("dcp.discovery.safe_http_get", transport):
                first = fetch_profile("https://example.com/.well-known/dcp.json", cache=cache)
                self.assertFalse(first.cached)
                calls_after_first = len(transport.calls)
                second = fetch_profile("https://example.com/.well-known/dcp.json", cache=cache)
                self.assertTrue(second.cached)
                self.assertEqual(len(transport.calls), calls_after_first, "second fetch should not hit the network")


if __name__ == "__main__":
    unittest.main()
