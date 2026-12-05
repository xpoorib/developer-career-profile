"""Low-level HTTP retrieval used by the GitHub and discovery integrations.

This is intentionally thin: it wraps :mod:`urllib.request` with explicit
timeouts, response size limits, and predictable error types. It does *not*
implement SSRF protection — that concern lives in :mod:`dcp.discovery`, which
wraps these calls with DNS resolution and IP-range checks. Trusted, fixed hosts
(such as ``api.github.com``) use this directly.
"""

from __future__ import annotations

import json as _json
from dataclasses import dataclass
from typing import Dict, Optional
from urllib import error as urlerror
from urllib import request as urlrequest

from .errors import DcpFetchError

#: Default maximum response size (5 MiB) to bound memory use from remote data.
DEFAULT_MAX_BYTES = 5 * 1024 * 1024


@dataclass
class HttpResponse:
    """A retrieved HTTP response."""

    status: int
    headers: Dict[str, str]
    body: bytes
    url: str

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")

    def json(self):
        return _json.loads(self.text)

    def header(self, name: str, default: Optional[str] = None) -> Optional[str]:
        return self.headers.get(name.lower(), default)


class _NoRedirect(urlrequest.HTTPRedirectHandler):
    """A redirect handler that returns the 3xx response instead of following."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def http_get(
    url: str,
    *,
    headers: Optional[Dict[str, str]] = None,
    timeout: float = 15.0,
    max_bytes: int = DEFAULT_MAX_BYTES,
    allow_redirects: bool = True,
) -> HttpResponse:
    """Perform a GET request and return an :class:`HttpResponse`.

    Network-level failures (timeout, connection refused, DNS errors) raise
    :class:`~dcp.errors.DcpFetchError`. HTTP error statuses (4xx/5xx) are
    *returned* as responses, not raised, so callers can inspect status codes and
    headers (e.g. rate-limit headers) and decide how to react.
    """
    request = urlrequest.Request(url, method="GET", headers=headers or {})
    opener = urlrequest.build_opener() if allow_redirects else urlrequest.build_opener(_NoRedirect)

    try:
        with opener.open(request, timeout=timeout) as response:
            body = response.read(max_bytes + 1)
            status = response.getcode()
            resp_headers = {k.lower(): v for k, v in response.headers.items()}
            final_url = response.geturl()
    except urlerror.HTTPError as exc:
        # HTTPError is also a response object; surface it for status inspection.
        body = exc.read(max_bytes + 1) if exc.fp else b""
        resp_headers = {k.lower(): v for k, v in (exc.headers or {}).items()}
        return HttpResponse(status=exc.code, headers=resp_headers, body=body, url=url)
    except urlerror.URLError as exc:
        raise DcpFetchError(f"request to {url} failed: {exc.reason}") from exc
    except OSError as exc:  # includes socket.timeout on some platforms
        raise DcpFetchError(f"request to {url} failed: {exc}") from exc

    if len(body) > max_bytes:
        raise DcpFetchError(f"response from {url} exceeds {max_bytes} bytes and was truncated")

    return HttpResponse(status=status, headers=resp_headers, body=body, url=final_url)
