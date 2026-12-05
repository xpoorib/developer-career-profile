"""Website discovery and remote DCP profile retrieval.

Defines and implements the standard discovery endpoint
``https://example.com/.well-known/dcp.json`` and the rules around it
(``specification/website-integration.md``):

* **Discovery order** for a site URL: the ``.well-known/dcp.json`` endpoint,
  then ``/dcp.json``, then an HTML ``<link rel="dcp">`` / ``<meta name="dcp">``
  pointer on the site root. A URL that already points at a DCP document is
  fetched directly.
* **SSRF protection.** Remote documents are untrusted input. Every host is
  resolved and only globally routable IP addresses are allowed; private,
  loopback, link-local (including cloud metadata), multicast, and reserved
  ranges are rejected. Redirects are re-validated at every hop. Credentials in
  URLs are rejected.
* **Bounded retrieval.** Requests use explicit timeouts and a response size
  cap. Responses are cached with a TTL (honoring ``Cache-Control: max-age``) and
  revalidated with ``ETag`` / ``If-None-Match``.
* **Source attribution and freshness.** Provenance (source URL, retrieval
  time, ETag, cache state) is returned separately and is never written into the
  author's document.

A small DNS-rebinding caveat is documented: validation resolves the hostname and
then the request re-resolves it. Deployments that require a hard guarantee
should additionally enforce egress filtering (the validation here is the
strong default).
"""

from __future__ import annotations

import ipaddress
import re
import socket
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

from .cache import BaseCache, CacheEntry, MemoryCache, default_cache_dir
from .errors import (
    DcpFetchError,
    DcpNotFoundError,
    DcpSecurityError,
    DcpSyntaxError,
    DcpValidationError,
)
from .http import HttpResponse, http_get
from .validator import DcpValidator

DEFAULT_TIMEOUT = 10.0
DEFAULT_MAX_BYTES = 2 * 1024 * 1024  # 2 MiB for profile documents
DEFAULT_CACHE_TTL = 86400  # 24 hours
MAX_REDIRECTS = 5

_LINK_RE = re.compile(
    r'<link\b[^>]*\brel=["\']dcp["\'][^>]*>', re.IGNORECASE
)
_LINK_HREF_RE = re.compile(r'\bhref=["\']([^"\']+)["\']', re.IGNORECASE)
_META_RE = re.compile(
    r'<meta\b[^>]*\bname=["\']dcp["\'][^>]*>', re.IGNORECASE
)
_META_CONTENT_RE = re.compile(r'\bcontent=["\']([^"\']+)["\']', re.IGNORECASE)
_CACHE_CONTROL_MAX_AGE_RE = re.compile(r"max-age=(\d+)", re.IGNORECASE)


@dataclass
class DiscoveryResult:
    """A discovered DCP document with provenance and freshness metadata."""

    document: Dict[str, Any]
    source: str
    retrieved_at: str
    cached: bool = False
    etag: Optional[str] = None
    cache_ttl: Optional[int] = None
    validation: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source": self.source,
            "retrievedAt": self.retrieved_at,
            "cached": self.cached,
            "etag": self.etag,
            "cacheTtlSeconds": self.cache_ttl,
            "valid": (self.validation or {}).get("valid"),
            "document": self.document,
        }


# --------------------------------------------------------------------------- #
# SSRF / URL safety
# --------------------------------------------------------------------------- #

def _is_global_ip(ip: ipaddress._BaseAddress) -> bool:
    return getattr(ip, "is_global", False)


def is_safe_url(url: str) -> Tuple[bool, str]:
    """Return ``(safe, reason)`` for a URL, applying SSRF protections."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return False, f"scheme {parsed.scheme!r} is not allowed (only http/https)"
    if parsed.username or parsed.password:
        return False, "URLs containing credentials are not allowed"
    host = parsed.hostname
    if not host:
        return False, "URL has no host"

    try:
        ipaddress.ip_address(host)
        is_ip = True
    except ValueError:
        is_ip = False

    if is_ip:
        ip = ipaddress.ip_address(host)
        if not _is_global_ip(ip):
            return False, f"address {host} is not globally routable"
        return True, "ok"

    # Resolve the hostname and require every address to be globally routable.
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        return False, f"could not resolve host {host!r}: {exc}"

    addresses = {info[4][0] for info in infos}
    if not addresses:
        return False, f"host {host!r} resolved to no addresses"
    for addr in addresses:
        try:
            ip = ipaddress.ip_address(addr)
        except ValueError:
            return False, f"resolved address {addr!r} is not a valid IP"
        if not _is_global_ip(ip):
            return False, f"host {host!r} resolves to non-global address {addr}"
    return True, "ok"


def safe_http_get(
    url: str,
    *,
    headers: Optional[Dict[str, str]] = None,
    timeout: float = DEFAULT_TIMEOUT,
    max_bytes: int = DEFAULT_MAX_BYTES,
    max_redirects: int = MAX_REDIRECTS,
) -> HttpResponse:
    """GET a URL with SSRF protection and bounded, validated redirects."""
    current = url
    total_bytes = 0
    for _ in range(max_redirects + 1):
        safe, reason = is_safe_url(current)
        if not safe:
            raise DcpSecurityError(f"blocked unsafe URL {current!r}: {reason}")

        response = http_get(
            current,
            headers=headers,
            timeout=timeout,
            max_bytes=max_bytes,
            allow_redirects=False,
        )
        total_bytes += len(response.body)
        if total_bytes > max_bytes:
            raise DcpFetchError(f"response exceeded {max_bytes} bytes across redirects")

        if response.status in (301, 302, 303, 307, 308):
            location = response.header("location")
            if not location:
                raise DcpFetchError(f"redirect from {current} missing Location header")
            current = urljoin(current, location)
            headers = None  # drop conditional headers across redirects
            continue

        return response

    raise DcpFetchError(f"too many redirects (>{max_redirects}) while fetching {url}")


# --------------------------------------------------------------------------- #
# Discovery
# --------------------------------------------------------------------------- #

def _looks_like_dcp_url(url: str) -> bool:
    path = urlparse(url).path.lower()
    return (
        ".well-known/dcp.json" in path
        or path.endswith(".dcp.json")
        or path.endswith("/dcp.json")
    )


def _candidate_urls(site_url: str) -> List[str]:
    parsed = urlparse(site_url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    return [
        f"{origin}/.well-known/dcp.json",
        f"{origin}/dcp.json",
    ]


def _parse_html_pointer(html_text: str, base_url: str) -> Optional[str]:
    """Find a DCP pointer (``<link rel="dcp">`` or ``<meta name="dcp">``)."""
    for link_tag in _LINK_RE.findall(html_text):
        href_match = _LINK_HREF_RE.search(link_tag)
        if href_match:
            return urljoin(base_url, href_match.group(1))
    for meta_tag in _META_RE.findall(html_text):
        content_match = _META_CONTENT_RE.search(meta_tag)
        if content_match:
            value = content_match.group(1)
            if value.startswith(("http://", "https://")):
                return value
            return urljoin(base_url, value)
    return None


def _ttl_from_headers(headers: Dict[str, str], default: int) -> int:
    cache_control = headers.get("cache-control", "")
    match = _CACHE_CONTROL_MAX_AGE_RE.search(cache_control)
    if match:
        return int(match.group(1))
    return default


def fetch_profile(
    url: str,
    *,
    cache: Optional[BaseCache] = None,
    timeout: float = DEFAULT_TIMEOUT,
    max_bytes: int = DEFAULT_MAX_BYTES,
    require_valid: bool = True,
    default_ttl: int = DEFAULT_CACHE_TTL,
    validator: Optional[DcpValidator] = None,
) -> DiscoveryResult:
    """Fetch and validate a DCP document from a direct DCP URL.

    Raises :class:`DcpNotFoundError` for 404/410, :class:`DcpFetchError` for
    other retrieval failures, :class:`DcpSecurityError` for blocked URLs,
    :class:`DcpSyntaxError` for malformed JSON, and
    :class:`DcpValidationError` (when ``require_valid``) for invalid documents.
    """
    cache = cache if cache is not None else MemoryCache()
    key = f"discovery:{url}"
    retrieved_at = _now_iso()

    entry = cache.get(key)
    if entry is not None and entry.value is not None:
        return DiscoveryResult(
            document=entry.value,
            source=url,
            retrieved_at=retrieved_at,
            cached=True,
            etag=entry.etag,
            cache_ttl=entry.ttl,
            validation=_validate_document(entry.value, validator, require_valid),
        )

    headers = {"Accept": "application/dcp+json, application/json"}
    if entry is not None and entry.etag:
        headers["If-None-Match"] = entry.etag

    response = safe_http_get(url, headers=headers, timeout=timeout, max_bytes=max_bytes)

    if response.status == 304 and entry is not None:
        # Revalidated: cache is still current.
        return DiscoveryResult(
            document=entry.value,
            source=url,
            retrieved_at=retrieved_at,
            cached=True,
            etag=entry.etag,
            cache_ttl=entry.ttl,
            validation=_validate_document(entry.value, validator, require_valid),
        )

    if response.status in (404, 410):
        raise DcpNotFoundError(f"no DCP document at {url} (HTTP {response.status})")
    if response.status >= 400:
        raise DcpFetchError(f"failed to fetch DCP document from {url} (HTTP {response.status})")

    content_type = response.header("content-type", "")
    if content_type and "json" not in content_type.lower() and "dcp" not in content_type.lower():
        raise DcpFetchError(f"unexpected content-type {content_type!r} for DCP document at {url}")

    from .validator import loads

    document = loads(response.text)
    validation = _validate_document(document, validator, require_valid)

    ttl = _ttl_from_headers(response.headers, default_ttl)
    cache.set(
        key,
        CacheEntry(
            value=document,
            created_at=time.time(),
            ttl=ttl,
            etag=response.header("etag"),
            source=url,
        ),
    )

    return DiscoveryResult(
        document=document,
        source=url,
        retrieved_at=retrieved_at,
        cached=False,
        etag=response.header("etag"),
        cache_ttl=ttl,
        validation=validation,
    )


def _validate_document(document: Any, validator: Optional[DcpValidator], require_valid: bool) -> Optional[Dict[str, Any]]:
    if validator is None:
        validator = DcpValidator()
    result = validator.validate(document)
    if require_valid and not result.valid:
        raise DcpValidationError("discovered document is not a valid DCP document", result)
    return result.to_dict()


def discover(
    url: str,
    *,
    cache: Optional[BaseCache] = None,
    timeout: float = DEFAULT_TIMEOUT,
    max_bytes: int = DEFAULT_MAX_BYTES,
    require_valid: bool = True,
    default_ttl: int = DEFAULT_CACHE_TTL,
    validator: Optional[DcpValidator] = None,
) -> DiscoveryResult:
    """Discover and retrieve a DCP profile from a website or direct URL.

    Resolution order for a site URL:

    1. ``https://host/.well-known/dcp.json``
    2. ``https://host/dcp.json``
    3. an HTML ``<link rel="dcp">`` / ``<meta name="dcp">`` pointer on the site
       root

    A URL that already points at a DCP document (``.well-known/dcp.json``,
    ``*.dcp.json``, or ``/dcp.json``) is fetched directly with no fallback.

    Returns a :class:`DiscoveryResult`. Raises :class:`DcpNotFoundError` when no
    document can be found.
    """
    cache = cache if cache is not None else MemoryCache()

    if _looks_like_dcp_url(url):
        return fetch_profile(
            url,
            cache=cache,
            timeout=timeout,
            max_bytes=max_bytes,
            require_valid=require_valid,
            default_ttl=default_ttl,
            validator=validator,
        )

    last_error: Optional[Exception] = None
    for candidate in _candidate_urls(url):
        try:
            return fetch_profile(
                candidate,
                cache=cache,
                timeout=timeout,
                max_bytes=max_bytes,
                require_valid=require_valid,
                default_ttl=default_ttl,
                validator=validator,
            )
        except DcpNotFoundError:
            continue
        except DcpSecurityError:
            raise
        except DcpValidationError:
            # A document was found but is invalid; surface it rather than
            # silently falling through to other candidates.
            raise
        except DcpFetchError as exc:
            last_error = exc
            continue

    # Fallback: look for an HTML pointer on the site root.
    try:
        root_response = safe_http_get(url, timeout=timeout, max_bytes=max_bytes)
        if root_response.status < 400:
            pointer = _parse_html_pointer(root_response.text, url)
            if pointer:
                return fetch_profile(
                    pointer,
                    cache=cache,
                    timeout=timeout,
                    max_bytes=max_bytes,
                    require_valid=require_valid,
                    default_ttl=default_ttl,
                    validator=validator,
                )
    except DcpSecurityError:
        raise
    except DcpFetchError as exc:
        last_error = exc

    if last_error is not None:
        raise DcpNotFoundError(f"no DCP document discovered at {url}: {last_error}")
    raise DcpNotFoundError(f"no DCP document discovered at {url}")


def _now_iso() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
