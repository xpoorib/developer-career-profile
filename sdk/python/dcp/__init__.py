"""Developer Career Profile (DCP) — Python SDK.

A dependency-free reference implementation of the DCP open standard for
developer resumes. The public API covers:

* Loading and serializing DCP documents: :func:`load`, :func:`loads`,
  :func:`dump`, :func:`dumps`.
* Validation: :func:`validate`, :func:`is_valid`, :class:`DcpValidator`,
  :class:`ValidationResult`.
* GitHub integration: :class:`GitHubClient`, :func:`sync_document`,
  :func:`apply_sync`.
* Website discovery: :func:`discover`, :func:`fetch_profile`,
  :class:`DiscoveryResult`.
* Helpers: :func:`sanitize_text`, :func:`sanitize_html`, version utilities.

See ``README.md`` and ``specification/`` for the standard itself.
"""

from __future__ import annotations

from .errors import (
    DcpConfigError,
    DcpDiscoveryError,
    DcpError,
    DcpFetchError,
    DcpGithubError,
    DcpGithubNotFoundError,
    DcpGithubRateLimitError,
    DcpNotFoundError,
    DcpRateLimitError,
    DcpSecurityError,
    DcpSyntaxError,
    DcpValidationError,
    DcpVersionError,
)
from .versioning import (
    SUPPORTED_DCP_VERSION,
    SemVer,
    compare_versions,
    parse_version,
    version_compatibility,
)
from .validator import (
    DcpValidator,
    ValidationIssue,
    ValidationResult,
    dump,
    dumps,
    is_valid,
    load,
    loads,
    validate,
)
from .github import GitHubClient, SyncReport, apply_sync, sync_document
from .discovery import DiscoveryResult, discover, fetch_profile
from .sanitize import escape_html, sanitize_html, sanitize_text

__version__ = "1.0.0"

__all__ = [
    # Loading / serialization
    "load",
    "loads",
    "dump",
    "dumps",
    # Validation
    "validate",
    "is_valid",
    "DcpValidator",
    "ValidationResult",
    "ValidationIssue",
    # GitHub
    "GitHubClient",
    "SyncReport",
    "apply_sync",
    "sync_document",
    # Discovery
    "discover",
    "fetch_profile",
    "DiscoveryResult",
    # Sanitization
    "sanitize_text",
    "sanitize_html",
    "escape_html",
    # Versioning
    "SUPPORTED_DCP_VERSION",
    "SemVer",
    "parse_version",
    "compare_versions",
    "version_compatibility",
    # Errors
    "DcpError",
    "DcpValidationError",
    "DcpSyntaxError",
    "DcpVersionError",
    "DcpDiscoveryError",
    "DcpNotFoundError",
    "DcpFetchError",
    "DcpRateLimitError",
    "DcpSecurityError",
    "DcpConfigError",
    "DcpGithubError",
    "DcpGithubNotFoundError",
    "DcpGithubRateLimitError",
    "__version__",
]
