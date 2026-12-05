"""Locate and load the normative DCP JSON Schema.

The schema has a single source of truth at ``schema/dcp.schema.json`` in the
repository. The SDK resolves it through a small candidate list so the reference
implementation works both from a source checkout and when the ``DCP_SCHEMA_PATH``
environment variable points at a specific file. Passing an explicit ``schema``
dict to the validator always takes precedence and keeps the SDK usable when the
schema file is not co-located (e.g. a published package).
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Dict, Optional

from .errors import DcpConfigError

_SCHEMA_FILENAME = "dcp.schema.json"


def _default_candidates() -> list:
    """Candidate paths for the schema, most specific first."""
    here = Path(__file__).resolve()
    candidates = [
        # sdk/python/dcp/schema.py -> repo root /schema/dcp.schema.json
        here.parents[3] / "schema" / _SCHEMA_FILENAME,
        # Package-adjacent copy, if a build steps one into the package.
        here.parent / _SCHEMA_FILENAME,
        here.parent / "schema" / _SCHEMA_FILENAME,
    ]
    env_path = os.environ.get("DCP_SCHEMA_PATH")
    if env_path:
        candidates.insert(0, Path(env_path))
    return candidates


def schema_path() -> Path:
    """Return the path to the schema file that will be loaded.

    Raises :class:`DcpConfigError` if no candidate exists.
    """
    for candidate in _default_candidates():
        if candidate.is_file():
            return candidate
    raise DcpConfigError(
        "could not locate dcp.schema.json; set DCP_SCHEMA_PATH or pass an explicit schema"
    )


def load_schema(path: Optional[os.PathLike] = None) -> Dict:
    """Load the DCP JSON Schema as a dictionary.

    Parameters
    ----------
    path:
        Optional explicit path to a schema file. Overrides discovery.
    """
    target = Path(path) if path is not None else schema_path()
    try:
        with open(target, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError as exc:
        raise DcpConfigError(f"schema file not found: {target}") from exc
    except json.JSONDecodeError as exc:
        raise DcpConfigError(f"schema file is not valid JSON: {target}: {exc}") from exc


_cached: Optional[Dict] = None


def get_schema() -> Dict:
    """Return the cached DCP schema, loading it on first use."""
    global _cached
    if _cached is None:
        _cached = load_schema()
    return _cached
