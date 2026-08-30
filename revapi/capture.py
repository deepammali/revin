"""
Capture infrastructure: open a profile in headless Playwright and capture
every HTTP response the browser makes.

The browser, when navigating to a LinkedIn profile, fires a coordinated
burst of HTTP requests to populate the UI:
  - Voyager JSON endpoints (legacy, still alive for some fields)
  - Voyager GraphQL (for the top card)
  - SDUI RSC payloads (for detail sections)

We hook page.on("response") and store every body >= 1KB. Field
extractors in `revapi.extractor` then walk the captured bodies via
regex + JSON walk to produce structured `ProfileData` fields.

Captures are kept in memory (not written to disk in the runtime path)
because they may contain session-related identifiers. The `revapi.research`
layer handles the offline capture-to-disk flow.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any, Iterable, Optional


# A response body that comes back from the browser, with the metadata
# needed to find the right one for a given field.
@dataclass
class CapturedResponse:
    url: str
    status: int
    content_type: str
    body_text: str
    body_json: Any = None  # parsed JSON if the body was valid JSON
    # When the response was captured (unix seconds).
    captured_at: float = 0.0
    # The size in bytes, populated when we read the body.
    body_size: int = 0

    @property
    def is_json(self) -> bool:
        return "json" in self.content_type.lower() or self.body_json is not None

    @property
    def is_rsc(self) -> bool:
        # SDUI RSC payloads come back as application/octet-stream and
        # start with the line-numbered RSC format.
        return self.body_text.startswith(("0:", "1:", "2:"))

    @property
    def is_html(self) -> bool:
        # Server-side-rendered HTML (the main profile page) — the
        # browser returns the full HTML with embedded React data.
        ct = (self.content_type or "").lower()
        return "html" in ct and not self.is_rsc


@dataclass
class Captures:
    """All responses captured during one profile-page session.

    `by_endpoint` is a flat list (newest last). `by_section` is a
    convenience grouping for the per-detail-page captures.
    """
    vanity: str
    by_endpoint: list[CapturedResponse] = field(default_factory=list)

    def all(self) -> list[CapturedResponse]:
        return list(self.by_endpoint)

    def json_only(self) -> list[CapturedResponse]:
        return [r for r in self.by_endpoint if r.is_json]

    def rsc_only(self) -> list[CapturedResponse]:
        return [r for r in self.by_endpoint if r.is_rsc]

    def find_by_url_substring(self, needle: str) -> list[CapturedResponse]:
        return [r for r in self.by_endpoint if needle in r.url]

    def find_by_url_regex(self, pattern: str) -> list[CapturedResponse]:
        rx = re.compile(pattern)
        return [r for r in self.by_endpoint if rx.search(r.url)]

    def first_by_url_substring(self, needle: str) -> Optional[CapturedResponse]:
        for r in self.by_endpoint:
            if needle in r.url:
                return r
        return None


# Body-size threshold below which we don't bother storing. 1KB filters
# out telemetry, CSS, JS asset responses.
_MIN_BODY_SIZE = 1024

# We exclude these content types entirely.
_SKIP_CONTENT_TYPES = (
    "text/css",
    "text/javascript",
    "application/javascript",
    "image/",
    "font/",
    "video/",
    "audio/",
)

# URL substrings to always skip.
_SKIP_URL_SUBSTRINGS = (
    "static.licdn.com",
    "media.licdn.com",
    ".css", ".js", ".woff", ".png", ".jpg", ".svg", ".ico", ".gif", ".webp",
    "/litms/allowlist",
    "/tscp-serving",
    "platform.linkedin.com",
)


def _is_worth_capturing(url: str, content_type: str, body_size: int) -> bool:
    if body_size < _MIN_BODY_SIZE:
        return False
    ct = (content_type or "").lower()
    for skip in _SKIP_CONTENT_TYPES:
        if skip in ct:
            return False
    for skip in _SKIP_URL_SUBSTRINGS:
        if skip in url.lower():
            return False
    return True


def _try_parse_json(text: str) -> Any:
    if not text:
        return None
    head = text[:200].lstrip()
    if not head.startswith(("{", "[")):
        return None
    try:
        import json
        return json.loads(text)
    except (ValueError, TypeError):
        return None


def attach_capture_handlers(page, captures: Captures) -> None:
    """Hook page.on("response") to write to `captures`.

    Use this with a Playwright Page object that's already navigated to
    a LinkedIn page. The page's existing auth context (cookies,
    storage_state) is used automatically.
    """
    import json as _json

    def on_response(response):
        try:
            url = response.url
            status = response.status
            content_type = response.headers.get("content-type", "")
            # Read the body. Playwright's response.body() returns bytes
            # for any response; we only need to read once.
            try:
                body_bytes = response.body()
            except Exception:
                return
            body_size = len(body_bytes)
            if not _is_worth_capturing(url, content_type, body_size):
                return
            try:
                body_text = body_bytes.decode("utf-8", errors="replace")
            except Exception:
                return
            body_json = None
            if "json" in content_type.lower() or "json" in url.lower():
                body_json = _try_parse_json(body_text)
            captures.by_endpoint.append(CapturedResponse(
                url=url,
                status=status,
                content_type=content_type,
                body_text=body_text,
                body_json=body_json,
                captured_at=time.time(),
                body_size=body_size,
            ))
        except Exception:
            # Never let a capture handler error crash the page.
            pass

    page.on("response", on_response)


def scroll_to_load(page, *, scroll_pause_ms: int = 1500, max_scrolls: int = 6) -> None:
    """Scroll the page in 600px increments to trigger lazy loads.

    Each scroll is followed by a short wait so the React app has time
    to fire the lazy-fetch request.
    """
    for i in range(max_scrolls):
        try:
            page.evaluate("window.scrollBy(0, 600)")
        except Exception:
            return
        try:
            page.wait_for_timeout(scroll_pause_ms)
        except Exception:
            return
    # Scroll back to top so the user sees the start of the page.
    try:
        page.evaluate("window.scrollTo(0, 0)")
    except Exception:
        pass
