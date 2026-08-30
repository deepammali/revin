"""
URL builders for Voyager REST endpoints.

Each builder takes a vanity (and optional parameters) and returns the
path that `VoyagerClient.get_voyager()` expects.

`family` is the GraphQL family name (e.g. "voyagerIdentityDashProfiles")
that the QueryIdRegistry stores. `hash` is the rotating suffix.
"""

from __future__ import annotations

from typing import Optional


def _ensure_vanity(vanity: str) -> str:
    return vanity.strip().strip("/")


# ---- Profile entity (header, about, summary) ----

def path_full_profile(vanity: str) -> str:
    """The richest single Voyager REST call for a profile — used as a fallback
    for the GraphQL `voyagerIdentityDashProfiles` variants."""
    v = _ensure_vanity(vanity)
    return f"/identity/dash/profiles?q=memberIdentity&memberIdentity={v}&decorationId=com.linkedin.voyager.dash.deco.identity.profile.FullProfileWithEntities-96"


def path_profile_view_legacy(vanity: str) -> str:
    """Legacy REST.li — `Profile` entity in `included[]`."""
    return f"/identity/profiles/{_ensure_vanity(vanity)}/profileView"


def path_top_card_photo(vanity: str) -> str:
    return f"/identity/profiles/{_ensure_vanity(vanity)}/topCardPhoto"


def path_network_info(vanity: str) -> str:
    return f"/identity/profiles/{_ensure_vanity(vanity)}/networkinfo"


# ---- Sections ----

def path_educations(vanity: str, start: int = 0, count: int = 100) -> str:
    return f"/identity/profiles/{_ensure_vanity(vanity)}/educations?start={start}&count={count}"


def path_skills(vanity: str, start: int = 0, count: int = 100) -> str:
    return f"/identity/profiles/{_ensure_vanity(vanity)}/skills?start={start}&count={count}"


def path_certifications(vanity: str, start: int = 0, count: int = 100) -> str:
    return f"/identity/profiles/{_ensure_vanity(vanity)}/certifications?start={start}&count={count}"


def path_projects(vanity: str, start: int = 0, count: int = 100) -> str:
    return f"/identity/profiles/{_ensure_vanity(vanity)}/projects?start={start}&count={count}"


def path_honors(vanity: str, start: int = 0, count: int = 100) -> str:
    return f"/identity/profiles/{_ensure_vanity(vanity)}/honors?start={start}&count={count}"


def path_recommendations(vanity: str, start: int = 0, count: int = 100,
                         q: str = "receivedRecommendations") -> str:
    return f"/identity/profiles/{_ensure_vanity(vanity)}/recommendations?start={start}&count={count}&q={q}"


def path_position_groups(vanity: str, start: int = 0, count: int = 100) -> str:
    return (
        f"/identity/profiles/{_ensure_vanity(vanity)}/positionGroups"
        f"?q=profilePositionGroups&start={start}&count={count}"
        f"&decorationId=com.linkedin.voyager.dash.deco.identity.profile.PositionGroupWithEntities-43"
    )


def path_contact_info(vanity: str) -> str:
    return f"/identity/profiles/{_ensure_vanity(vanity)}/profileContactInfo"


# ---- Activity / feed ----

def path_feed_updates(vanity: str, member_id: str, start: int = 0, count: int = 20) -> str:
    return (
        f"/feed/updates?profileId={member_id}"
        f"&q=memberShareFeed&moduleKey=member-share"
        f"&count={count}&start={start}"
    )


# ---- GraphQL family names (no hash) — used to look up in QueryIdRegistry ----

GRAPHQL_FAMILIES = {
    "profile": "voyagerIdentityDashProfiles",
    "profile_components": "voyagerIdentityDashProfileComponents",
    "profile_cards": "voyagerIdentityDashProfileCards",
    "profile_summary": "voyagerIdentityDashProfileSummary",
    "profile_position_groups": "voyagerIdentityDashProfilePositionGroups",
    "profile_position_cards": "voyagerIdentityDashProfilePositionCards",
    "profile_educations": "voyagerIdentityDashProfileEducations",
    "profile_skills": "voyagerIdentityDashProfileSkills",
    "profile_contact_info": "voyagerIdentityDashProfileContactInfo",
    "profile_projects": "voyagerIdentityDashProfileProjects",
    "profile_recommendations": "voyagerIdentityDashProfileRecommendations",
    "profile_featured": "voyagerIdentityDashProfileFeatured",
    "profile_updates": "voyagerFeedDashProfileUpdates",
    "global_navs": "voyagerFeedDashGlobalNavs",
}
