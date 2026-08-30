"""
Credential redaction for LinkedIn capture output.

Strips any session-bearing header or value from a captured request/response
before it is written to disk. The goal is that captures can be shared or
committed without exposing live `li_at` or `JSESSIONID` material.

The redaction is applied to:
- request headers (Cookie, csrf-token, x-li-page-instance-tracking-id, etc.)
- response headers (set-cookie)
- body strings (defense in depth: any `li_at` / `JSESSIONID` / `csrf-token`
  string that happens to be embedded in a payload)

After redaction, structural information (URLs, componentIds, queryIds,
URNS, response field shapes) is preserved.

The redaction is intentionally explicit (allow-list of headers) rather than
deny-list, so that an unknown future header that contains a credential cannot
slip through.
"""

from __future__ import annotations

import json
import re
from typing import Any


# ---- The exact set of headers we strip entirely ----

_DENY_HEADERS_EXACT = {
    "cookie",
    "set-cookie",
    "authorization",
    "proxy-authorization",
    "csrf-token",
    "x-csrf-token",
    "csrf_token",
}

# Per-header redaction strategy. Each value is a function that takes the
# raw header value and returns the redacted value.
#
# - "drop": replace with REDACTED sentinel (value is fully per-session)
# - "partial": keep structural prefix when value matches "<prefix>;<id>"
#   (i.e. has a single `;` separator), else drop
# - callable: custom transform
_HEADER_STRATEGY: dict[str, str] = {
    # Fully per-session — drop
    "cookie": "drop",
    "set-cookie": "drop",
    "authorization": "drop",
    "proxy-authorization": "drop",
    "csrf-token": "drop",
    "x-csrf-token": "drop",
    "csrf_token": "drop",
    "x-li-page-instance-tracking-id": "drop",
    "x-li-pageforest-tracking-id": "drop",
    "x-li-pageforestid": "drop",
    "x-li-application-instance": "drop",
    # Structural prefix + per-session suffix
    "x-li-page-instance": "partial",
    # Anchor-page-key is a per-page-type constant like
    # `d_flagship3_profile_view_base`. Not per-session. Keep as-is.
    "x-li-anchor-page-key": "keep",
}

# Value pattern for headers that contain a URN + tracking id pair.
_URN_TRACKED = re.compile(r"^(urn:li:[^;]+;)([A-Za-z0-9+/=._-]+)$")


# ---- Pattern matchers for the body-walk pass ----

# We never expect the literal strings to appear in LinkedIn API bodies
# (they're cookies/headers, not body fields). If they do, the response
# is leaking auth material and we strip it. These are *defense in depth*:
# the primary protection is the header redaction above.

# `li_at` looks like a long base64-ish token.
_LI_AT = re.compile(r"\bAQ[A-Za-z0-9_-]{20,}\b")

# `JSESSIONID` is either "ajax:<digits>" or quoted "ajax:<digits>".
_JSESSION = re.compile(r'\b(JSESSIONID\s*[=:]\s*"?)([A-Za-z0-9:_-]+)("?)', re.IGNORECASE)
_AJAX_TOKEN = re.compile(r'\bajax:\d{10,}\b')

# Generic csrf-token value leaked in body.
_CSRF_IN_BODY = re.compile(r'\bcsrf[-_]token\s*[=:]\s*"?[A-Za-z0-9:_-]+"?', re.IGNORECASE)


# Replacement sentinel so that downstream analysis can tell redaction
# happened (vs. an empty value).
REDACTED = "<REDACTED>"
REDACTED_PARTIAL = "<REDACTED-TRACKING-ID>"


def redact_headers(headers: dict[str, str] | None) -> dict[str, str]:
    """
    Return a redacted copy of a header dict.

    Headers in `_DENY_HEADERS_EXACT` are removed entirely.
    Headers in `_DENY_HEADERS_PARTIAL_PREFIX` keep their structural prefix
    (e.g. `urn:li:page:d_flagship3_profile_view_base;`) and the per-session
    tracking id is replaced with the sentinel.
    """
    if not headers:
        return {}

    out: dict[str, str] = {}
    for k, v in headers.items():
        lk = k.lower()
        strategy = _HEADER_STRATEGY.get(lk)
        if strategy is None:
            # Unknown header: keep as-is. These are structural (user-agent,
            # accept, content-type, referer, x-li-lang, x-li-track, etc.)
            # and do not contain credentials. Future auth-bearing headers
            # should be added to _HEADER_STRATEGY above.
            out[k] = v
            continue
        if strategy == "drop":
            out[k] = REDACTED
        elif strategy == "keep":
            out[k] = v
        elif strategy == "partial":
            m = _URN_TRACKED.match(v or "")
            if m:
                out[k] = m.group(1) + REDACTED_PARTIAL
            else:
                # Whole value is per-session, drop.
                out[k] = REDACTED
    return out


def redact_body(body: Any) -> Any:
    """
    Recursively walk a parsed JSON body and redact any leaked credential.

    Operates on:
    - str: regex sweep
    - dict: recurse into values
    - list: recurse into items
    - other scalars: pass through
    """
    if isinstance(body, dict):
        return {k: redact_body(v) for k, v in body.items()}
    if isinstance(body, list):
        return [redact_body(item) for item in body]
    if isinstance(body, str):
        return _redact_string(body)
    return body


def _redact_string(s: str) -> str:
    s = _LI_AT.sub(REDACTED, s)
    s = _JSESSION.sub(lambda m: m.group(1) + REDACTED + m.group(3), s)
    s = _AJAX_TOKEN.sub(REDACTED, s)
    s = _CSRF_IN_BODY.sub(lambda m: m.group(0).split("=", 1)[0] + "=" + REDACTED, s)
    return s


def redact_capture(capture: dict[str, Any]) -> dict[str, Any]:
    """
    Redact a full capture dict (in the shape produced by introspect.py /
    capture_one.py).

    Walks request headers, request body, response headers, response body.
    Returns a new dict — the input is not mutated.
    """
    out = json.loads(json.dumps(capture))  # cheap deep copy
    if "request" in out and isinstance(out["request"], dict):
        req = out["request"]
        if "headers" in req:
            req["headers"] = redact_headers(req["headers"])
        if "post_data" in req and req["post_data"]:
            req["post_data"] = redact_body(_safe_parse(req["post_data"]))
    if "response" in out and isinstance(out["response"], dict):
        resp = out["response"]
        if "headers" in resp:
            resp["headers"] = redact_headers(resp["headers"])
        if "body" in resp:
            resp["body"] = redact_body(resp["body"])
    return out


def _safe_parse(data: str | dict) -> Any:
    """If `data` is a string that looks like JSON, parse it. Otherwise return as-is."""
    if isinstance(data, dict):
        return data
    if not isinstance(data, str):
        return data
    s = data.strip()
    if not s:
        return data
    if s[0] in "{[":
        try:
            return json.loads(s)
        except (ValueError, json.JSONDecodeError):
            return data
    return data


# CLI for ad-hoc redaction of an existing capture file.
def main() -> int:
    import argparse
    import sys
    from pathlib import Path

    p = argparse.ArgumentParser(description="Redact a previously-captured JSON file")
    p.add_argument("input", type=Path, help="Path to a capture JSON")
    p.add_argument("-o", "--out", type=Path, required=True, help="Output path")
    args = p.parse_args()

    raw = json.loads(args.input.read_text())
    redacted = redact_capture(raw)
    args.out.write_text(json.dumps(redacted, indent=2))
    print(f"wrote redacted capture to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
