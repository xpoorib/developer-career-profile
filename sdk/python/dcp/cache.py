"""A small, dependency-free cache with time-to-live (TTL) support.

Used by the GitHub integration and website discovery to honor provider cache
directives and to reduce API calls. Two backends are provided:

* :class:`MemoryCache` — process-local, useful for tests and short-lived runs.
* :class:`FileCache` — persists entries as JSON files so repeated invocations
  (and the reference viewer) do not re-hit remote services.

Both backends implement the same :class:`BaseCache` interface and store entries
as :class:`CacheEntry` objects carrying the value, creation time, TTL, and an
optional entity tag for conditional requests.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional


@dataclass
class CacheEntry:
    """A single cached value with provenance and freshness metadata."""

    value: Any
    created_at: float
    ttl: Optional[float] = None
    etag: Optional[str] = None
    source: Optional[str] = None

    @property
    def expires_at(self) -> Optional[float]:
        if self.ttl is None:
            return None
        return self.created_at + self.ttl

    def is_fresh(self, now: Optional[float] = None) -> bool:
        """Return True if the entry is still within its TTL window."""
        if self.ttl is None:
            return True
        now = time.time() if now is None else now
        return now < self.expires_at


class BaseCache:
    """Interface for cache backends."""

    def get(self, key: str) -> Optional[CacheEntry]:  # pragma: no cover - interface
        raise NotImplementedError

    def set(self, key: str, entry: CacheEntry) -> None:  # pragma: no cover - interface
        raise NotImplementedError

    def clear(self) -> None:  # pragma: no cover - interface
        raise NotImplementedError


class MemoryCache(BaseCache):
    """In-process cache backed by a dictionary."""

    def __init__(self) -> None:
        self._store: Dict[str, CacheEntry] = {}

    def get(self, key: str) -> Optional[CacheEntry]:
        entry = self._store.get(key)
        if entry is None:
            return None
        if not entry.is_fresh():
            del self._store[key]
            return None
        return entry

    def set(self, key: str, entry: CacheEntry) -> None:
        self._store[key] = entry

    def clear(self) -> None:
        self._store.clear()


class FileCache(BaseCache):
    """Filesystem cache. Each key maps to one JSON file."""

    def __init__(self, directory: os.PathLike) -> None:
        self._dir = Path(directory)
        self._dir.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        # Hash-free but safe: restrict to a conservative character set and cap
        # length, then append a short digest to avoid collisions while keeping
        # the file name filesystem-safe.
        import hashlib

        safe = "".join(c if c.isalnum() or c in "-_.:" else "_" for c in key)
        digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]
        return self._dir / f"{safe[:80]}_{digest}.json"

    def get(self, key: str) -> Optional[CacheEntry]:
        path = self._path(key)
        if not path.is_file():
            return None
        try:
            with open(path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
        except (json.JSONDecodeError, OSError):
            return None
        entry = CacheEntry(
            value=raw.get("value"),
            created_at=raw.get("created_at", 0),
            ttl=raw.get("ttl"),
            etag=raw.get("etag"),
            source=raw.get("source"),
        )
        if not entry.is_fresh():
            try:
                path.unlink()
            except OSError:
                pass
            return None
        return entry

    def set(self, key: str, entry: CacheEntry) -> None:
        path = self._path(key)
        payload = {
            "value": entry.value,
            "created_at": entry.created_at,
            "ttl": entry.ttl,
            "etag": entry.etag,
            "source": entry.source,
        }
        # Atomic write: write to a temp file in the same directory, then rename.
        fd, tmp = tempfile.mkstemp(dir=self._dir, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False, sort_keys=True)
            os.replace(tmp, path)
        except OSError:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

    def clear(self) -> None:
        for child in self._dir.iterdir():
            if child.is_file() and child.suffix == ".json":
                try:
                    child.unlink()
                except OSError:
                    pass


def default_cache_dir() -> Path:
    """Return a sensible default cache directory for the current user."""
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join(
        os.path.expanduser("~"), ".cache"
    )
    return Path(base) / "dcp"
