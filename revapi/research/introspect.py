"""
Generic Playwright network listener + capture.

Visits one or more URLs, logs every XHR/fetch request and its response
into a redacted JSON file. Use this for ad-hoc exploration:

    python revapi/introspect.py <url> [--out traffic.json]

Or to record everything for a profile page (recommended first step
before doing the per-route captures):

    python revapi/introspect.py https://www.linkedin.com/in/deepammali/ \\
        --out revapi/snippets/deepammali-full-traffic.json

For the heavy lift, prefer `capture_one.py` and `run_captures.py` —
they use the same machinery but are more opinionated.

The capture is always redacted via `revapi.redact` before being
written to disk, so cookies, csrf-tokens, and tracking IDs never
make it into the output.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

# The existing engine code uses `from scraper.X import Y` (top-level
# `scraper` package, not `engine.scraper`). So we add `engine/` to
# sys.path so those imports resolve.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_ENGINE_DIR = _PROJECT_ROOT / "engine"
for p in (str(_PROJECT_ROOT), str(_ENGINE_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from scraper.browser import BrowserManager  # noqa: E402
from scraper.config import DEFAULT_CONFIG  # noqa: E402

from revapi.research.redact import redact_capture  # noqa: E402


# URL predicates — we only keep XHR/fetch-like requests, not images / CSS.
_INTERESTING_RESOURCE_TYPES = {"xhr", "fetch", "document", "other"}


def _is_interesting(url: str) -> bool:
    """Filter out static assets, telemetry, and chrome-internal URLs."""
    if not url:
        return False
    u = url.lower()
    # Skip static CDNs and tracking beacons
    drop = (
        "static.licdn.com",
        "media.licdn.com/dms/image",
        "/platform-telemetry/",
        "/li/track",
        "px.ads.linkedin.com",
        "snap.licdn.com",
        "dsp.lytics.io",
        ".css",
        ".woff",
        ".png",
        ".jpg",
        ".svg",
        ".ico",
    )
    for marker in drop:
        if marker in u:
            return False
    return True


def _safe_body_text(body: bytes | str | None) -> tuple[str, str | None]:
    """Decode a body to text. Returns (text, content_type_or_None)."""
    if body is None:
        return "", None
    if isinstance(body, str):
        return body, None
    try:
        return body.decode("utf-8", errors="replace"), None
    except Exception:
        return "", None


def _parse_json(text: str) -> Any:
    """Try to parse as JSON. Return raw text on failure."""
    text = text.strip()
    if not text:
        return None
    if text[0] not in "{[":
        return text
    try:
        return json.loads(text)
    except (ValueError, json.JSONDecodeError):
        return text


class Introspector:
    """
    Hook a Playwright page and accumulate every interesting request/response
    pair. Call `attach(page)` before any navigation, then call `snapshot()`
    to extract the data.

    A single Introspector instance can be reused across multiple page
    navigations. Each call to `clear()` resets the accumulator.
    """

    def __init__(self) -> None:
        self._entries: list[dict[str, Any]] = []
        self._pending: dict[str, dict[str, Any]] = {}

    def clear(self) -> None:
        self._entries = []
        self._pending = {}

    def attach(self, page) -> None:
        """Wire up the request/response listeners on a Playwright page."""
        page.on("request", self._on_request(page))
        page.on("response", self._on_response(page))
        page.on("requestfailed", self._on_failed(page))

    def _on_request(self, page):
        def handler(request):
            try:
                if not _is_interesting(request.url):
                    return
                self._pending[request.url + "::" + (request.post_data or "")] = {
                    "method": request.method,
                    "url": request.url,
                    "headers": dict(request.headers or {}),
                    "post_data": request.post_data,
                    "started_at": time.time(),
                    "resource_type": request.resource_type,
                }
            except Exception as e:
                # Logging the error is enough; never crash the listener.
                print(f"[introspect] request hook error: {e}", file=sys.stderr)
        return handler

    def _on_response(self, page):
        def handler(response):
            try:
                key = response.url + "::" + ""
                # Best effort match — post_data is not on the response side.
                # We match by URL only and append; multiple requests for the
                # same URL get appended in order.
                entry = {
                    "method": response.request.method,
                    "url": response.url,
                    "status": response.status,
                    "content_type": response.headers.get("content-type", ""),
                    "headers": dict(response.headers or {}),
                    "request_headers": dict(response.request.headers or {}),
                    "post_data": response.request.post_data,
                    "finished_at": time.time(),
                }
                # Try to read the body — only for XHR/fetch (small enough).
                if response.request.resource_type in _INTERESTING_RESOURCE_TYPES:
                    try:
                        body_bytes = response.body()
                    except Exception as e:
                        entry["body_error"] = f"could not read body: {e}"
                        body_bytes = b""
                    body_text, _ = _safe_body_text(body_bytes)
                    entry["body_text"] = body_text
                    entry["body_json"] = _parse_json(body_text)
                self._entries.append(entry)
            except Exception as e:
                print(f"[introspect] response hook error: {e}", file=sys.stderr)
        return handler

    def _on_failed(self, page):
        def handler(request):
            try:
                if not _is_interesting(request.url):
                    return
                self._entries.append({
                    "method": request.method,
                    "url": request.url,
                    "status": 0,
                    "error": request.failure,
                    "post_data": request.post_data,
                    "request_headers": dict(request.headers or {}),
                })
            except Exception:
                pass
        return handler

    def snapshot(self) -> list[dict[str, Any]]:
        """Return the current list of captured entries (a copy)."""
        return list(self._entries)


def capture_url(page, url: str, *, wait_selector: str | None = None,
                wait_ms: int = 3000, scroll: bool = False) -> list[dict[str, Any]]:
    """
    Navigate to `url`, optionally wait for a selector, optionally scroll to
    bottom (triggers lazy loads), then return captured traffic.

    Does NOT clear the introspector — call `.clear()` first if you want
    a per-URL snapshot.
    """
    page.goto(url, wait_until="domcontentloaded", timeout=DEFAULT_CONFIG.browser.timeout)
    if wait_selector:
        try:
            page.wait_for_selector(wait_selector, timeout=DEFAULT_CONFIG.browser.timeout)
        except Exception:
            # Selector may not exist on challenge pages; non-fatal.
            pass
    if scroll:
        try:
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(wait_ms)
        except Exception:
            pass
    page.wait_for_timeout(wait_ms)
    return []  # use introspector.snapshot() to read


def main() -> int:
    p = argparse.ArgumentParser(description="Capture LinkedIn network traffic for one or more URLs")
    p.add_argument("url", nargs="+", help="URL(s) to navigate to (in order)")
    p.add_argument("--out", type=Path, required=True, help="Output JSON file (redacted)")
    p.add_argument("--storage-state", type=Path, default=Path("storage_state.json"),
                   help="Path to Playwright storage state (default: storage_state.json)")
    p.add_argument("--cookies-json", type=Path, default=Path("cookies.json"),
                   help="Path to cookies.json (fallback if no storage state)")
    p.add_argument("--headless", action="store_true", help="Run headless")
    p.add_argument("--wait-ms", type=int, default=2500, help="Post-navigation wait (ms)")
    p.add_argument("--scroll", action="store_true", help="Scroll to bottom of each page after load")
    p.add_argument("--include-paths", nargs="*", default=[],
                   help="If set, only keep entries whose URL contains one of these substrings")
    args = p.parse_args()

    args.out.parent.mkdir(parents=True, exist_ok=True)

    # Decide which auth source to use
    storage_state = args.storage_state if args.storage_state.exists() else None
    if storage_state is None and not args.cookies_json.exists():
        print("ERROR: neither storage_state.json nor cookies.json found. "
              "See revapi/header-requirements.md.", file=sys.stderr)
        return 1

    captured: list[dict[str, Any]] = []

    cfg = DEFAULT_CONFIG.browser
    cfg = type(cfg)(**{**cfg.__dict__, "headless": args.headless or cfg.headless})

    with BrowserManager(cfg) as bm:
        with bm.new_context() as ctx:
            if storage_state is not None:
                # Playwright's API: load_storage_state on a context requires
                # creating a context with the storage_state option, OR
                # using `context.add_cookies` from the file. We use the latter
                # to keep BrowserManager unaware.
                state = json.loads(storage_state.read_text())
                cookies = state.get("cookies", [])
                if cookies:
                    ctx.add_cookies(cookies)
            else:
                # Fall back to cookies.json. Two formats are common: linkedin's
                # raw cookie list (array) and EditThisCookie exports.
                raw = json.loads(args.cookies_json.read_text())
                if isinstance(raw, dict) and "cookies" in raw:
                    cookies = raw["cookies"]
                else:
                    cookies = raw
                ctx.add_cookies(cookies)

            page = ctx.new_page()
            intro = Introspector()
            intro.attach(page)

            for url in args.url:
                print(f"[introspect] navigating to {url}", file=sys.stderr)
                intro.clear()
                try:
                    page.goto(url, wait_until="domcontentloaded", timeout=cfg.timeout)
                    if args.scroll:
                        try:
                            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                        except Exception:
                            pass
                    page.wait_for_timeout(args.wait_ms)
                except Exception as e:
                    print(f"[introspect] navigation error: {e}", file=sys.stderr)

                page_entries = intro.snapshot()
                if args.include_paths:
                    page_entries = [e for e in page_entries
                                    if any(p in e.get("url", "") for p in args.include_paths)]
                # Each entry gets wrapped as a "request" + "response" pair
                # so the same shape as capture_one.py is produced.
                for e in page_entries:
                    captured.append({
                        "meta": {
                            "url_navigated": url,
                            "captured_at": time.time(),
                        },
                        "request": {
                            "method": e.get("method"),
                            "url": e.get("url"),
                            "headers": e.get("request_headers") or e.get("headers") or {},
                            "post_data": e.get("post_data"),
                        },
                        "response": {
                            "status": e.get("status", 0),
                            "content_type": e.get("content_type"),
                            "headers": e.get("headers") or {},
                            "body_text": e.get("body_text"),
                            "body_json": e.get("body_json"),
                        },
                    })

    redacted = redact_capture({"entries": captured, "total": len(captured)})
    args.out.write_text(json.dumps(redacted, indent=2))
    print(f"[introspect] wrote {len(captured)} entries (redacted) to {args.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
