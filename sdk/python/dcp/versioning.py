"""DCP version parsing, comparison, and compatibility rules.

DCP uses Semantic Versioning (``MAJOR.MINOR.PATCH``) with optional
pre-release and build metadata. The compatibility policy is intentionally
conservative and is documented in ``specification/versioning.md``:

* **Major** version mismatches are incompatible. A document whose major version
  is newer than the validator supports is rejected (``unsupported-major``). An
  older major version is accepted with a warning (``deprecated-major``) and
  processed best-effort, because older majors are, by definition, a subset of
  what newer tooling understands.
* **Minor** additions are backward compatible. A document whose minor version
  is newer than the validator supports is accepted (``newer-minor``) with a
  warning: unknown optional fields and structures are preserved verbatim.
* **Patch** differences carry no compatibility impact.

This module is intentionally small and dependency-free so the policy is easy to
re-implement and audit in any language.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Tuple

#: The DCP version this reference implementation of the schema and SDK targets.
SUPPORTED_DCP_VERSION = "1.0.0"

_SEMVER_RE = re.compile(
    r"^(?P<major>0|[1-9][0-9]*)"
    r"\.(?P<minor>0|[1-9][0-9]*)"
    r"\.(?P<patch>0|[1-9][0-9]*)"
    r"(?:-(?P<pre>[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+(?P<build>[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$"
)

#: Result status codes returned by :func:`version_compatibility`.
OK = "ok"
NEWER_MINOR = "newer-minor"
OLDER_MAJOR = "deprecated-major"
NEWER_MAJOR = "unsupported-major"
INVALID = "invalid"


@dataclass(frozen=True)
class SemVer:
    """A parsed semantic version."""

    major: int
    minor: int
    patch: int
    pre: str = ""
    build: str = ""
    original: str = ""

    def __str__(self) -> str:  # pragma: no cover - trivial
        return self.original or f"{self.major}.{self.minor}.{self.patch}"


def parse_version(value: object) -> SemVer:
    """Parse a version string into a :class:`SemVer`.

    Raises :class:`ValueError` if the string is not a valid semantic version.
    """
    if not isinstance(value, str):
        raise ValueError(f"version must be a string, got {type(value).__name__}")
    match = _SEMVER_RE.match(value)
    if not match:
        raise ValueError(f"invalid semantic version: {value!r}")
    return SemVer(
        major=int(match.group("major")),
        minor=int(match.group("minor")),
        patch=int(match.group("patch")),
        pre=match.group("pre") or "",
        build=match.group("build") or "",
        original=value,
    )


def _core_tuple(v: SemVer) -> Tuple[int, int, int]:
    return (v.major, v.minor, v.patch)


def compare_versions(a: SemVer, b: SemVer) -> int:
    """Return -1, 0, or 1 comparing ``a`` to ``b`` (pre-release sorts first)."""
    ca, cb = _core_tuple(a), _core_tuple(b)
    if ca != cb:
        return -1 if ca < cb else 1
    # Equal core: a version without pre-release is greater than one with.
    if a.pre == b.pre:
        return 0
    if not a.pre:
        return 1
    if not b.pre:
        return -1
    return -1 if a.pre < b.pre else 1


def version_compatibility(
    document_version: object, supported_version: str = SUPPORTED_DCP_VERSION
) -> Tuple[str, str]:
    """Classify how a document version relates to the supported version.

    Returns a ``(status, message)`` tuple where ``status`` is one of
    :data:`OK`, :data:`NEWER_MINOR`, :data:`OLDER_MAJOR`,
    :data:`NEWER_MAJOR`, or :data:`INVALID`.
    """
    try:
        doc = parse_version(document_version)
    except ValueError:
        return INVALID, f"invalid semantic version: {document_version!r}"

    try:
        sup = parse_version(supported_version)
    except ValueError as exc:  # pragma: no cover - supported version is ours
        return INVALID, f"invalid supported version: {exc}"

    if doc.major > sup.major:
        return (
            NEWER_MAJOR,
            f"document version {doc} uses major version {doc.major}, which is newer "
            f"than supported major {sup.major}; the document cannot be fully "
            "validated and should be handled best-effort only",
        )
    if doc.major < sup.major:
        return (
            OLDER_MAJOR,
            f"document version {doc} uses an older major version than supported "
            f"({sup}); accepted best-effort with reduced validation",
        )
    if doc.minor > sup.minor:
        return (
            NEWER_MINOR,
            f"document version {doc} is newer than supported {sup} within the same "
            "major version; accepted, unknown fields are preserved as extensions",
        )
    return OK, f"document version {doc} is compatible with supported {sup}"
