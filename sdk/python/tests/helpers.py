"""Shared helpers for the DCP Python test suite."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

REPO_ROOT = Path(__file__).resolve().parents[3]
MANIFEST_PATH = REPO_ROOT / "test" / "manifest.json"


def load_manifest() -> Dict[str, Any]:
    with open(MANIFEST_PATH, "r", encoding="utf-8") as fh:
        return json.load(fh)


def read_doc(relative_path: str) -> Any:
    path = REPO_ROOT / relative_path
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


class FakeResponse:
    """A minimal stand-in for :class:`dcp.http.HttpResponse` for tests."""

    def __init__(self, status: int, body: Any = None, headers: Dict[str, str] = None, url: str = "") -> None:
        self.status = status
        self._headers = {k.lower(): v for k, v in (headers or {}).items()}
        if body is None:
            self._body = b""
        elif isinstance(body, (bytes, bytearray)):
            self._body = bytes(body)
        else:
            self._body = json.dumps(body).encode("utf-8")
        self.url = url

    @property
    def body(self) -> bytes:
        return self._body

    @property
    def headers(self) -> Dict[str, str]:
        return dict(self._headers)

    @property
    def text(self) -> str:
        return self._body.decode("utf-8", errors="replace")

    def json(self):
        return json.loads(self._body)

    def header(self, name: str, default=None):
        return self._headers.get(name.lower(), default)
