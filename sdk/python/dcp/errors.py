"""Exception hierarchy for the DCP SDK.

All errors raised by the SDK derive from :class:`DcpError` so callers can catch
every DCP-related failure with a single ``except`` clause, or target specific
subclasses for finer control.
"""

from __future__ import annotations


class DcpError(Exception):
    """Base class for every error raised by the DCP SDK."""


# --- Validation ---------------------------------------------------------------

class DcpValidationError(DcpError):
    """Raised when a document is not a valid DCP document.

    Carries the :class:`~dcp.validator.ValidationResult` describing every
    problem found so callers can render a full report rather than only the
    first failure.
    """

    def __init__(self, message: str, result=None) -> None:
        super().__init__(message)
        self.result = result


class DcpSyntaxError(DcpValidationError):
    """Raised when a DCP file is not well-formed JSON."""


class DcpSchemaError(DcpValidationError):
    """Raised when a document violates the DCP JSON Schema."""


class DcpVersionError(DcpValidationError):
    """Raised when a document uses an incompatible DCP version."""


# --- Discovery / network ------------------------------------------------------

class DcpDiscoveryError(DcpError):
    """Base class for errors during website discovery and remote retrieval."""


class DcpNotFoundError(DcpDiscoveryError):
    """Raised when no DCP document could be discovered at a location."""


class DcpFetchError(DcpDiscoveryError):
    """Raised when a remote resource could not be retrieved."""


class DcpRateLimitError(DcpFetchError):
    """Raised when a remote service reports or is expected to enforce a rate limit."""


class DcpSecurityError(DcpError):
    """Raised when a request is rejected by the SSRF / URL safety layer."""


class DcpConfigError(DcpError):
    """Raised for misconfiguration, e.g. a missing or invalid schema path."""


# --- GitHub -------------------------------------------------------------------

class DcpGithubError(DcpError):
    """Base class for GitHub integration errors."""


class DcpGithubNotFoundError(DcpGithubError):
    """Raised when a GitHub user or repository does not exist or is private."""


class DcpGithubRateLimitError(DcpGithubError):
    """Raised when the GitHub API rate limit is exhausted."""
