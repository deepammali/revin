"""
VoyagerClient — runtime API client for LinkedIn's Voyager REST + GraphQL + SDUI.

Wraps a Playwright `BrowserContext` so that cookies, csrf-token, and TLS
fingerprint stay aligned with the browser session.

The client exposes three call styles:
- `get_voyager(path, params)` — Voyager REST.li
- `graphql(query_id, variables)` — Voyager GraphQL
- `sdui_component(component_id, payload)` — SDUI RSC component endpoint

Every call returns a `dict` parsed from JSON. Errors are translated to
typed `VoyagerError` subclasses (see `exceptions.py`).
"""

from __future__ import annotations

import json
import re
import time
from typing import Any, Optional
from urllib.parse import quote, urlencode

from .exceptions import (
    AuthError,
    GraphQLError,
    NotFoundError,
    RateLimitError,
    SDUIError,
    VoyagerError,
)


_VOYAGER_BASE = "https://www.linkedin.com/voyager/api"
_GRAPHQL_BASE = f"{_VOYAGER_BASE}/graphql"
_SDUI_BASE = "https://www.linkedin.com/flagship-web/rsc-action/actions/component"

_VOYAGER_ACCEPT = "application/vnd.linkedin.normalized+json+2.1"
_GRAPHQL_ACCEPT = "application/vnd.linkedin.normalized+json+2.1"
_SDUI_ACCEPT = "application/json"


class VoyagerClient:
    """
    A thin wrapper around a Playwright `BrowserContext` that knows how to
    make Voyager REST, GraphQL, and SDUI calls.

    The context is reused (it holds the cookies + TLS state). csrf-token
    is derived from the `JSESSIONID` cookie on every call so a mid-session
    rotation is handled transparently.
    """

    def __init__(self, context: Any, page: Any) -> None:
        # Avoid importing playwright at module level so non-runtime code
        # (e.g. tests) can construct a VoyagerClient with a mock.
        self._context = context
        self._page = page
        # Per-load page-instance meta (set lazily from the page).
        self._page_instance: Optional[str] = None
        self._page_instance_at: float = 0.0

    # ---- public API ----

    def get_voyager(self, path: str, *, params: Optional[dict] = None) -> dict:
        """Voyager REST.li GET. `path` starts with `/`, e.g. `/identity/profiles/v/skills`."""
        url = self._build_voyager_url(path, params)
        return self._request("GET", url, kind="voyager")

    def graphql(self, query_id: str, *, variables: Optional[dict] = None) -> dict:
        """
        Voyager GraphQL call. `query_id` is `voyagerIdentityDashProfiles.<hash>` etc.
        `variables` is a dict that gets URL-encoded as `(key:value,key:value)`.
        """
        var_str = self._encode_graphql_variables(variables or {})
        url = f"{_GRAPHQL_BASE}?{urlencode({'queryId': query_id, 'variables': var_str})}"
        return self._request("GET", url, kind="graphql")

    def sdui_component(self, component_id: str, payload: dict) -> dict:
        """POST to the SDUI component endpoint."""
        url = f"{_SDUI_BASE}?{urlencode({'componentId': component_id})}"
        return self._request("POST", url, kind="sdui", data=json.dumps(payload))

    def page(self) -> Any:
        """Return the underlying Playwright page (used by refresh and DOM fallback)."""
        return self._page

    def context(self) -> Any:
        """Return the underlying Playwright context."""
        return self._context

    def url_for_vanity(self, vanity: str, path: str = "/") -> str:
        return f"https://www.linkedin.com/in/{vanity}/{path.lstrip('/')}"

    # ---- internals ----

    def _build_voyager_url(self, path: str, params: Optional[dict]) -> str:
        full = f"{_VOYAGER_BASE}{path}" if not path.startswith(_VOYAGER_BASE) else path
        if params:
            return f"{full}?{urlencode(params, doseq=True)}"
        return full

    def _encode_graphql_variables(self, variables: dict) -> str:
        """
        GraphQL variables are URL-encoded as `(key:value,key:value)` parenthesized list.
        This is LinkedIn's specific (non-standard) format.
        """
        if not variables:
            return "()"
        parts = []
        for k, v in variables.items():
            if isinstance(v, (dict, list)):
                v = json.dumps(v, separators=(",", ":"))
            elif isinstance(v, bool):
                v = "true" if v else "false"
            parts.append(f"{quote(str(k))}:{quote(str(v), safe='')}")
        return f"({','.join(parts)})"

    def _request(self, method: str, url: str, *, kind: str, data: Optional[str] = None) -> dict:
        csrf = self._csrf_token()
        page_instance = self._current_page_instance()
        accept = _SDUI_ACCEPT if kind == "sdui" else _VOYAGER_ACCEPT

        headers = {
            "csrf-token": csrf,
            "x-restli-protocol-version": "2.0.0",
            "accept": accept,
            "x-li-lang": "en_US",
            "x-li-track": '{"clientVersion":"1.13.45173","mpName":"voyager-web","osName":"web","timezoneOffset":0,"timezone":"America/Los_Angeles","deviceFormFactor":"DESKTOP","mpVersion":"voyager-web","displayDensity":1,"displayWidth":1920,"displayHeight":1080}',
            "origin": "https://www.linkedin.com",
            "referer": "https://www.linkedin.com/",
        }
        if page_instance:
            headers["x-li-page-instance"] = page_instance
        if kind == "sdui":
            headers["content-type"] = "application/json"
            headers["x-li-rsc-stream"] = "true"
            headers["x-li-application-version"] = "0.2.7335"

        response = self._context.request.fetch(
            url, method=method, headers=headers, data=data, timeout=30,
        )
        return self._process_response(response, url, kind)

    def _process_response(self, response: Any, url: str, kind: str) -> dict:
        status = response.status
        body_text = ""
        try:
            body_text = response.text() if hasattr(response, "text") else ""
        except Exception:
            body_text = ""

        body: Any = None
        if body_text:
            try:
                body = json.loads(body_text)
            except (ValueError, json.JSONDecodeError):
                body = None

        if 200 <= status < 300:
            if kind == "graphql" and isinstance(body, dict) and body.get("errors"):
                raise GraphQLError(
                    f"GraphQL returned errors: {body['errors']}",
                    status=status, endpoint=url, response=body,
                    errors=body["errors"],
                )
            return body if isinstance(body, dict) else {}

        if status == 403:
            raise AuthError(f"403 from {url}", status=status, endpoint=url, response=body_text)
        if status == 404:
            raise NotFoundError(f"404 from {url}", status=status, endpoint=url, response=body_text)
        if status == 429:
            raise RateLimitError(f"429 from {url}", status=status, endpoint=url, response=body_text)
        raise VoyagerError(
            f"HTTP {status} from {url}", status=status, endpoint=url, response=body_text,
        )

    def _csrf_token(self) -> str:
        cookies = self._context.cookies()
        for c in cookies:
            if c.get("name") == "JSESSIONID":
                v = c.get("value", "")
                if v.startswith('"') and v.endswith('"'):
                    v = v[1:-1]
                return v
        raise AuthError("No JSESSIONID cookie in context (session expired?)")

    def _current_page_instance(self) -> Optional[str]:
        """
        Read the page-instance meta from the current page. Cache for 5
        seconds — LinkedIn rotates it per-page-load, not per-request.
        """
        now = time.time()
        if self._page_instance and (now - self._page_instance_at) < 5.0:
            return self._page_instance
        try:
            v = self._page.evaluate("""() => {
              const m = document.querySelector('meta[name="page-instance"]');
              return m ? m.getAttribute('content') : null;
            }""")
        except Exception:
            v = None
        if v:
            self._page_instance = v
            self._page_instance_at = now
        return self._page_instance
