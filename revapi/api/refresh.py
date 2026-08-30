"""
Auto-refresh on 403 / unknown queryId.

When `VoyagerClient` raises `AuthError` (403) or `NotFoundError` (404),
we want to:
  1. Capture fresh traffic for the affected route to learn the new
     queryId (or confirm the endpoint has moved).
  2. Update the `QueryIdRegistry` so the next call uses the fresh value.
  3. Retry the original call.
  4. If retry also fails, raise `RefreshFailure` so the caller falls
     back to DOM extraction.

The capture step reuses the introspector + redaction logic from
`revapi.research`. The refresh is synchronous — the user's request
waits for it (typical 2-5s).
"""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any, Optional
from urllib.parse import parse_qs, urlparse

from .exceptions import (
    AuthError,
    NotFoundError,
    RefreshFailure,
    VoyagerError,
)
from .registry import QueryIdRegistry


logger = logging.getLogger(__name__)


# Map GraphQL family name -> known URL substring patterns that indicate
# a queryId belongs to that family. We use this to extract the family
# from a captured URL.
_FAMILY_PATTERNS = [
    ("voyagerIdentityDashProfiles", "voyagerIdentityDashProfiles."),
    ("voyagerIdentityDashProfileComponents", "voyagerIdentityDashProfileComponents."),
    ("voyagerIdentityDashProfileCards", "voyagerIdentityDashProfileCards."),
    ("voyagerIdentityDashProfileSummary", "voyagerIdentityDashProfileSummary."),
    ("voyagerIdentityDashProfilePositionGroups", "voyagerIdentityDashProfilePositionGroups."),
    ("voyagerIdentityDashProfilePositionCards", "voyagerIdentityDashProfilePositionCards."),
    ("voyagerIdentityDashProfileEducations", "voyagerIdentityDashProfileEducations."),
    ("voyagerIdentityDashProfileSkills", "voyagerIdentityDashProfileSkills."),
    ("voyagerIdentityDashProfileContactInfo", "voyagerIdentityDashProfileContactInfo."),
    ("voyagerIdentityDashProfileProjects", "voyagerIdentityDashProfileProjects."),
    ("voyagerIdentityDashProfileRecommendations", "voyagerIdentityDashProfileRecommendations."),
    ("voyagerIdentityDashProfileFeatured", "voyagerIdentityDashProfileFeatured."),
    ("voyagerFeedDashProfileUpdates", "voyagerFeedDashProfileUpdates."),
    ("voyagerFeedDashGlobalNavs", "voyagerFeedDashGlobalNavs."),
    ("voyagerFeedDashMainFeed", "voyagerFeedDashMainFeed."),
]


_QUERY_ID_RE = re.compile(r"(voyager[A-Za-z]+\.[a-f0-9]{32})")


def extract_query_id_from_url(url: str) -> Optional[str]:
    """Pull `voyagerXxxDashYyy.<hash>` out of a URL's `queryId` parameter."""
    parsed = urlparse(url)
    qs = parse_qs(parsed.query)
    qid = (qs.get("queryId") or [None])[0]
    if qid and _QUERY_ID_RE.match(qid):
        return qid
    # Fallback: search the URL for any queryId-shaped string.
    m = _QUERY_ID_RE.search(url)
    return m.group(1) if m else None


def family_from_query_id(qid: str) -> Optional[str]:
    """Given a full queryId, return its family name (the part before `.`)."""
    for family, needle in _FAMILY_PATTERNS:
        if qid.startswith(needle) or qid == family:
            return family
    # Generic fallback: split on the first `.` and check it starts with `voyager`
    if "." in qid:
        family = qid.split(".", 1)[0]
        if family.startswith("voyager"):
            return family
    return None


def refresh_query_id(
    client: Any,
    registry: QueryIdRegistry,
    *,
    family: str,
    navigate_url: str,
) -> Optional[str]:
    """
    Capture a single URL, extract the new queryId for `family`, and
    update the registry.

    Returns the new full queryId (e.g. `voyagerIdentityDashProfiles.deadbeef...`)
    on success, or `None` if no queryId for `family` was found in the capture.
    """
    page = client.page()
    # The introspector machinery from revapi.research is heavyweight; here
    # we use a lightweight inline capture because we only need URLs.
    captured_urls: list[str] = []

    def on_request(request):
        captured_urls.append(request.url)

    page.on("request", on_request)
    try:
        try:
            page.goto(navigate_url, wait_until="domcontentloaded", timeout=30000)
        except Exception as e:
            logger.warning(f"refresh: navigation to {navigate_url} failed: {e}")
            return None
        # Give LinkedIn a moment to fire any GraphQL calls.
        page.wait_for_timeout(2500)
    finally:
        page.remove_listener("request", on_request)

    # Find the first queryId-shaped URL whose family matches.
    for url in captured_urls:
        qid = extract_query_id_from_url(url)
        if qid is None:
            continue
        if family_from_query_id(qid) == family:
            registry.set(family, qid)
            logger.info(f"refresh: updated queryId for {family} -> {qid}")
            return qid
    return None


def handle_queryid_error(
    client: Any,
    registry: QueryIdRegistry,
    family: str,
    *,
    navigate_url: str,
) -> str:
    """
    Reusable entry point for any GraphQL field that hit a 403/404. Captures
    the route, updates the registry, and returns the new full queryId.

    Raises `RefreshFailure` if the refresh didn't yield a usable queryId.
    """
    new_qid = refresh_query_id(
        client, registry, family=family, navigate_url=navigate_url,
    )
    if not new_qid:
        raise RefreshFailure(
            f"Auto-refresh did not find a fresh queryId for {family!r}",
        )
    return new_qid


# URL to navigate for refreshing each family. Conservative: use the
# main profile page, which fires GlobalNav and possibly Profile
# components. Per-family overrides would be more targeted but require
# knowing the right "warmup" page for each — this defaults to safe.
DEFAULT_REFRESH_NAVIGATION = "https://www.linkedin.com/in/williamhgates/"


def handle_403(
    client: Any,
    registry: QueryIdRegistry,
    original_error: VoyagerError,
) -> dict:
    """
    Called by the runtime when a call returns 403. Attempts to refresh
    the most likely family based on the endpoint URL, then retries.

    Returns the refreshed response dict on success.
    Raises `RefreshFailure` if the family is unknown or the refresh fails.
    """
    url = original_error.endpoint or ""
    qid = extract_query_id_from_url(url)
    family = family_from_query_id(qid) if qid else None
    if not family:
        raise RefreshFailure(
            f"Cannot determine family from 403 endpoint: {url!r}",
        )
    new_qid = handle_queryid_error(
        client, registry, family=family,
        navigate_url=DEFAULT_REFRESH_NAVIGATION,
    )
    # Retry with the new queryId.
    return client.graphql(new_qid, variables={})
