"""Sanitization helpers for untrusted, externally-sourced content.

Data retrieved from GitHub, websites, or any remote provider is untrusted
input. Before it is rendered (into HTML, a PDF, or a terminal), it must be
sanitized to prevent injection and to bound memory/CPU use. These helpers
provide the small, well-defined set of operations the DCP reference tools need:

* :func:`sanitize_text` — normalize whitespace, strip control characters, and
  optionally truncate. This is the default for any free-text field.
* :func:`escape_html` — HTML-escape a string for safe inline rendering.
* :func:`sanitize_html` — escape a string and collapse whitespace, suitable for
  rendering description/biography fields in HTML.

These are deliberately conservative: they escape rather than attempt to
"clean" HTML, because allowing any markup from external sources is a security
risk. Renderers MUST apply these functions to every externally-sourced string
before output.
"""

from __future__ import annotations

import html
import re

_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_WS_RE = re.compile(r"[ \t\r\f\v]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")

#: Default maximum length applied to sanitized free text.
DEFAULT_MAX_LENGTH = 5000


def sanitize_text(value: object, max_length: int = DEFAULT_MAX_LENGTH) -> str:
    """Normalize and sanitize a free-text string from an external source.

    Non-string inputs are coerced to ``str``. Control characters are removed,
    runs of horizontal whitespace are collapsed to a single space, excessive
    blank lines are reduced, and the result is truncated to ``max_length``
    characters (with a trailing ellipsis when truncation occurs).
    """
    if value is None:
        return ""
    text = value if isinstance(value, str) else str(value)
    text = _CONTROL_RE.sub("", text)
    text = _WS_RE.sub(" ", text)
    text = _MULTI_NEWLINE_RE.sub("\n\n", text)
    text = text.strip()
    if max_length is not None and len(text) > max_length:
        text = text[: max(0, max_length - 1)].rstrip() + "…"
    return text


def escape_html(value: object) -> str:
    """HTML-escape a value for safe inline rendering."""
    if value is None:
        return ""
    return html.escape(str(value), quote=True)


def sanitize_html(value: object, max_length: int = DEFAULT_MAX_LENGTH) -> str:
    """Sanitize free text and HTML-escape it for safe rendering.

    This is the recommended helper for rendering externally-sourced description
    or biography fields into HTML: the text is normalized/truncated first, then
    fully escaped so any markup in the source is shown as literal text.
    """
    return escape_html(sanitize_text(value, max_length=max_length))
