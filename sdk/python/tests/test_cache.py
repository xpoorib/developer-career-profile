"""Tests for the TTL cache backends."""

from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path

from dcp.cache import CacheEntry, FileCache, MemoryCache


class MemoryCacheTests(unittest.TestCase):
    def test_set_and_get(self):
        cache = MemoryCache()
        cache.set("k", CacheEntry(value={"a": 1}, created_at=time.time(), ttl=60))
        entry = cache.get("k")
        self.assertIsNotNone(entry)
        self.assertEqual(entry.value, {"a": 1})

    def test_expired_entry_not_returned(self):
        cache = MemoryCache()
        cache.set("k", CacheEntry(value=1, created_at=time.time() - 100, ttl=60))
        self.assertIsNone(cache.get("k"))

    def test_no_ttl_never_expires(self):
        cache = MemoryCache()
        cache.set("k", CacheEntry(value=1, created_at=time.time() - 100000, ttl=None))
        self.assertIsNotNone(cache.get("k"))

    def test_clear(self):
        cache = MemoryCache()
        cache.set("k", CacheEntry(value=1, created_at=time.time(), ttl=60))
        cache.clear()
        self.assertIsNone(cache.get("k"))


class FileCacheTests(unittest.TestCase):
    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            cache = FileCache(Path(d))
            cache.set("user:octocat", CacheEntry(value={"login": "octocat"}, created_at=time.time(), ttl=60, etag="W/x"))
            entry = cache.get("user:octocat")
            self.assertIsNotNone(entry)
            self.assertEqual(entry.value, {"login": "octocat"})
            self.assertEqual(entry.etag, "W/x")

    def test_expired_entry_removed(self):
        with tempfile.TemporaryDirectory() as d:
            cache = FileCache(Path(d))
            cache.set("k", CacheEntry(value=1, created_at=time.time() - 100, ttl=60))
            self.assertIsNone(cache.get("k"))

    def test_clear_removes_entries(self):
        with tempfile.TemporaryDirectory() as d:
            cache = FileCache(Path(d))
            cache.set("k", CacheEntry(value=1, created_at=time.time(), ttl=60))
            cache.clear()
            self.assertIsNone(cache.get("k"))

    def test_bad_key_is_filesystem_safe(self):
        with tempfile.TemporaryDirectory() as d:
            cache = FileCache(Path(d))
            cache.set("weird/../key:with spaces", CacheEntry(value=1, created_at=time.time(), ttl=60))
            self.assertIsNotNone(cache.get("weird/../key:with spaces"))


if __name__ == "__main__":
    unittest.main()
