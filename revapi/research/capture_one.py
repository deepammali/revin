"""
Capture a single detail route for one vanity.

Navigates to the route, records the network traffic, matches the
captured request against the predicted endpoints in `routes.py`, and
writes a redacted capture JSON.

Usage:
    python revapi/capture_one.py \\
        --vanity deepammali \\
        --route skills \\
        --out revapi/captures/deepammali/details-skills.json
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_ENGINE_DIR = _PROJECT_ROOT / "engine"
for p in (str(_PROJECT_ROOT), str(_ENGINE_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from scraper.browser import BrowserManager  # noqa: E402
from scraper.config import DEFAULT_CONFIG  # noqa: E402

from revapi.research.introspect import Introspector  # noqa: E402
from revapi.research.redact import redact_capture  # noqa: E402
from revapi.research.routes import build_url, lookup  # noqa: E402


def _authenticate_context(ctx, storage_state: Path, cookies_json: Path) -> None:
    if storage_state.exists():
        state = json.loads(storage_state.read_text())
        cookies = state.get("cookies", [])
        if cookies:
            ctx.add_cookies(cookies)
            return
    if cookies_json.exists():
        raw = json.loads(cookies_json.read_text())
        cookies = raw.get("cookies", []) if isinstance(raw, dict) else raw
        if cookies:
            ctx.add_cookies(cookies)
            return
    raise RuntimeError(
        f"No auth source found: neither {storage_state} nor {cookies_json} exist. "
        f"See revapi/header-requirements.md."
    )


def _match_predictions(entry: dict, route_entry: dict) -> tuple[int | None, str | None]:
    """
    Compare a captured entry against the route's prediction list.

    Returns (matched_index, matched_prediction) or (None, None).
    """
    from re import escape, search
    url = entry.get("url", "") or ""
    for i, prediction in enumerate(route_entry["predictions"]):
        # Strip method + scheme for substring matching against the
        # captured URL (which has scheme).
        needle = prediction
        for prefix in ("GET ", "POST ", "ServerRequest "):
            if needle.startswith(prefix):
                needle = needle[len(prefix):]
                break
        if "://" in needle:
            needle = needle.split("://", 1)[1]
        # Drop query strings for a more forgiving match.
        needle_no_qs = needle.split("?", 1)[0]
        # Predictions use `<v>`, `<id>`, `<hash>` as placeholders. Replace
        # them with permissive regex patterns BEFORE escaping the rest.
        from re import sub as _re_sub
        for placeholder, replacement in (("<v>", "[^/?#]+"), ("<id>", "[^/?#]+"), ("<hash>", "[a-f0-9]+")):
            needle_no_qs = _re_sub(escape(placeholder), replacement, needle_no_qs)
        # Now escape any remaining regex metacharacters in the literal
        # segments and search.
        # Split on the placeholders' replacement patterns, escape each
        # literal segment, and join with the placeholders.
        parts: list[str] = []
        for placeholder, replacement in (("<v>", "[^/?#]+"), ("<id>", "[^/?#]+"), ("<hash>", "[a-f0-9]+")):
            literal, _, rest = needle_no_qs.partition(replacement)
            if not rest:
                continue
            parts.append(escape(literal))
            parts.append(replacement)
            needle_no_qs = rest
        parts.append(escape(needle_no_qs))
        pattern = "".join(parts)
        if search(pattern, url):
            return i, prediction
    return None, None


def _select_best_entry(entries: list[dict], route_entry: dict) -> tuple[dict | None, int | None, str | None]:
    """
    Pick the entry most likely to be the backing endpoint for the route.

    Strategy:
      1. If the entry's URL matches one of the `match_keys`, prefer it.
      2. Else if the entry's URL matches one of the `predictions`, accept it.
      3. Else return (None, None, None).
    """
    # Pass 1: match_keys
    for e in entries:
        url = e.get("url", "") or ""
        for key in route_entry.get("match_keys", []):
            if key in url:
                return e, 0, route_entry["predictions"][0]
    # Pass 2: prediction regex
    for e in entries:
        idx, pred = _match_predictions(e, route_entry)
        if idx is not None:
            return e, idx, pred
    return None, None, None


def capture_route(vanity: str, route_name: str, *, storage_state: Path,
                  cookies_json: Path, headless: bool = True,
                  wait_ms: int = 3000, scroll: bool = True) -> dict:
    route_entry = lookup(route_name)
    if route_entry is None:
        raise KeyError(f"Unknown route: {route_name}")

    url = build_url(vanity, route_entry["path"])
    cfg = DEFAULT_CONFIG.browser
    cfg = type(cfg)(**{**cfg.__dict__, "headless": headless or cfg.headless})

    started = time.time()
    with BrowserManager(cfg) as bm:
        with bm.new_context() as ctx:
            _authenticate_context(ctx, storage_state, cookies_json)
            page = ctx.new_page()
            intro = Introspector()
            intro.attach(page)
            nav_status = "ok"
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=cfg.timeout)
            except Exception as e:
                nav_status = f"error: {e}"
            if scroll:
                try:
                    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                except Exception:
                    pass
            page.wait_for_timeout(wait_ms)
            entries = intro.snapshot()

    duration_ms = int((time.time() - started) * 1000)
    best, matched_idx, matched_pred = _select_best_entry(entries, route_entry)

    outcome = "no-match"
    if nav_status != "ok":
        outcome = "nav-error"
    elif best is None:
        outcome = "no-match"
    else:
        status = best.get("status", 0) or 0
        if 200 <= status < 300:
            outcome = "ok"
        elif status == 403:
            outcome = "auth-fail"
        elif status == 404:
            outcome = "not-found"
        elif status == 0:
            outcome = "network-error"
        else:
            outcome = f"http-{status}"

    capture: dict = {
        "meta": {
            "vanity": vanity,
            "route": route_name,
            "slug": route_entry["slug"],
            "url": url,
            "captured_at": time.time(),
            "duration_ms": duration_ms,
            "nav_status": nav_status,
            "outcome": outcome,
            "matched_prediction_index": matched_idx,
            "matched_prediction": matched_pred,
            "navigated_predicted_endpoints": route_entry["predictions"],
            "description": route_entry["description"],
        },
        "matched_entry": best,
        "all_entries": entries,
    }
    return capture


def main() -> int:
    p = argparse.ArgumentParser(description="Capture a single detail route for one vanity")
    p.add_argument("--vanity", required=True, help="LinkedIn vanity (e.g. 'deepammali')")
    p.add_argument("--route", required=True,
                   help="Route name (one of the keys in routes.ROUTES or routes.WARMUP_ROUTES)")
    p.add_argument("--out", type=Path, required=True, help="Output JSON path (will be redacted)")
    p.add_argument("--storage-state", type=Path, default=Path("storage_state.json"))
    p.add_argument("--cookies-json", type=Path, default=Path("cookies.json"))
    p.add_argument("--headless", action="store_true")
    p.add_argument("--wait-ms", type=int, default=3000)
    p.add_argument("--no-scroll", action="store_true",
                   help="Don't scroll to bottom (skip lazy loads)")
    args = p.parse_args()

    args.out.parent.mkdir(parents=True, exist_ok=True)

    capture = capture_route(
        args.vanity,
        args.route,
        storage_state=args.storage_state,
        cookies_json=args.cookies_json,
        headless=args.headless,
        wait_ms=args.wait_ms,
        scroll=not args.no_scroll,
    )

    redacted = redact_capture(capture)
    args.out.write_text(json.dumps(redacted, indent=2))

    outcome = capture["meta"]["outcome"]
    matched = capture["meta"]["matched_prediction"] or "(no match)"
    print(f"[capture_one] {args.vanity}/{args.route} → {outcome}")
    print(f"[capture_one] matched: {matched}")
    print(f"[capture_one] wrote {args.out} ({len(redacted.get('all_entries', []))} entries)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
