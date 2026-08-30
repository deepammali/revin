"""
Parsers — Voyager REST / GraphQL / SDUI responses → values for `ProfileData` fields.

Each parser takes the parsed JSON response and returns either:
- a primitive (str, int, etc.) for scalar fields
- a list of typed dicts (each matching a Pydantic model in `engine/scraper/models.py`)
  for array fields
- `None` if the response doesn't contain the field

The parsers are deliberately permissive: a missing key yields `""` or `[]`,
not an exception. This is because Voyager responses are heterogeneous
across profile types (e.g. a profile with no `experience[]` returns
`{"elements": []}`, while a profile with experience returns a different
shape). Permissive parsers mean one parser handles all cases.

The parsers are also deliberately a bit naive — they walk the top-level
shape. Once we have real captures in `revapi/research/captures/`, these
will be tightened. The structure (one function per field, taking the
response and returning the typed value) is the important part; the
shape-handling can be filled in as we learn it.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from . import endpoints


logger = logging.getLogger(__name__)


# ---- Helper: extract the Profile entity from a Voyager response ----

def find_profile_entity(included: list[dict]) -> Optional[dict]:
    """
    Given a Voyager response's `included[]` array, return the first entity
    that looks like a `Profile`. Heuristic: has `firstName` or `publicIdentifier`.
    """
    for entity in included:
        if not isinstance(entity, dict):
            continue
        if "firstName" in entity and "lastName" in entity:
            return entity
        if "publicIdentifier" in entity and "entityUrn" in entity:
            return entity
    return None


def find_urn_index(included: list[dict]) -> dict[str, dict]:
    """Build a `urn -> entity` index from `included[]`."""
    out: dict[str, dict] = {}
    for entity in included:
        if not isinstance(entity, dict):
            continue
        urn = entity.get("entityUrn") or entity.get("*entityUrn")
        if isinstance(urn, str):
            out[urn] = entity
    return out


# ---- Header parsers ----

def parse_name_from_graphql(response: dict) -> str:
    """Top-level GraphQL response (with `included[]`). Returns the full name."""
    included = response.get("included") or []
    profile = find_profile_entity(included)
    if not profile:
        return ""
    first = profile.get("firstName") or ""
    last = profile.get("lastName") or ""
    return f"{first} {last}".strip()


def parse_headline_from_graphql(response: dict) -> str:
    included = response.get("included") or []
    profile = find_profile_entity(included)
    if not profile:
        return ""
    return profile.get("headline") or ""


def parse_location_from_graphql(response: dict) -> str:
    included = response.get("included") or []
    profile = find_profile_entity(included)
    if not profile:
        return ""
    loc = profile.get("location")
    if isinstance(loc, dict):
        return loc.get("defaultLocalizedName") or loc.get("countryCode") or ""
    return str(loc or "")


def parse_profile_picture_url_from_graphql(response: dict) -> str:
    included = response.get("included") or []
    profile = find_profile_entity(included)
    if not profile:
        return ""
    pic = profile.get("profilePicture")
    if not isinstance(pic, dict):
        return ""
    display = pic.get("displayImageReference") or pic.get("displayImage")
    if not isinstance(display, dict):
        return ""
    vector = display.get("vectorImage") or {}
    root = vector.get("rootUrl", "")
    artifacts = vector.get("artifacts") or []
    if not artifacts:
        return root
    # Pick the largest artifact by width.
    best = max(artifacts, key=lambda a: (a.get("width") or 0) * (a.get("height") or 0))
    seg = (best.get("fileIdentifyingUrlPathSegment")
           or best.get("urlSegment")
           or "")
    return f"{root}{seg}"


def parse_connection_count_from_graphql(response: dict) -> Optional[int]:
    included = response.get("included") or []
    profile = find_profile_entity(included)
    if not profile:
        return None
    for key in ("connectionsCount", "connectionCount", "numConnections"):
        v = profile.get(key)
        if isinstance(v, int):
            return v
        if isinstance(v, dict) and isinstance(v.get("numConnections"), int):
            return v["numConnections"]
    return None


def parse_follower_count_from_graphql(response: dict) -> Optional[int]:
    included = response.get("included") or []
    profile = find_profile_entity(included)
    if not profile:
        return None
    for key in ("followersCount", "followerCount", "numFollowers"):
        v = profile.get(key)
        if isinstance(v, int):
            return v
    return None


# ---- About / summary ----

def parse_about_from_graphql(response: dict) -> str:
    included = response.get("included") or []
    profile = find_profile_entity(included)
    if not profile:
        return ""
    return profile.get("summary") or profile.get("about") or ""


def parse_about_from_rest(response: dict) -> str:
    data = response.get("data") or {}
    return data.get("summary") or data.get("about") or ""


# ---- Sections (Education, Experience, Skills, etc.) ----

def _parse_section_items(response: dict, *, data_key: str = "elements") -> list[dict]:
    """
    Generic Voyager REST section parser.

    Most section responses look like:
        {
          "data": {
            "*elements": ["urn:li:fsd_position:1234", ...]  (references)
            or
            "elements": [{...item...}, ...]  (embedded)
          }
        }
    Or:
        {
          "elements": [...]
        }

    We try both shapes.
    """
    out: list[dict] = []
    data = response.get("data")
    if isinstance(data, dict):
        # First, embedded elements
        elems = data.get(data_key) or data.get("*elements")
        if isinstance(elems, list):
            for item in elems:
                if isinstance(item, dict):
                    out.append(item)
            if out:
                return out
        # Second, URN references
        urns = data.get("*elements")
        if isinstance(urns, list):
            index = find_urn_index(response.get("included") or [])
            for urn in urns:
                entity = index.get(urn)
                if entity:
                    out.append(entity)
            if out:
                return out
    # Third, top-level elements
    elems = response.get("elements")
    if isinstance(elems, list):
        for item in elems:
            if isinstance(item, dict):
                out.append(item)
    return out


def parse_experience_from_rest(response: dict) -> list[dict]:
    """Parse the `positionGroups` REST response into ExperienceItem-shaped dicts."""
    items = _parse_section_items(response, data_key="elements")
    out: list[dict] = []
    for item in items:
        # `PositionGroup` shape: title, companyName, timePeriod, description, location
        time_period = item.get("timePeriod") or {}
        start = time_period.get("startDate") or {}
        end = time_period.get("endDate") or {}
        out.append({
            "title": item.get("title") or "",
            "company": item.get("companyName") or "",
            "location": (item.get("location") or {}).get("defaultLocalizedName", "")
                       if isinstance(item.get("location"), dict) else (item.get("location") or ""),
            "start_date": _format_date(start),
            "end_date": _format_date(end),
            "duration": item.get("dateRange") or "",
            "description": item.get("description") or "",
            "employment_type": item.get("employmentType") or "",
        })
    return out


def parse_education_from_rest(response: dict) -> list[dict]:
    items = _parse_section_items(response, data_key="elements")
    out: list[dict] = []
    for item in items:
        time_period = item.get("timePeriod") or {}
        start = time_period.get("startDate") or {}
        end = time_period.get("endDate") or {}
        out.append({
            "school": item.get("schoolName") or item.get("school") or "",
            "degree": item.get("degreeName") or "",
            "field_of_study": item.get("fieldOfStudy") or "",
            "start_date": _format_date(start),
            "end_date": _format_date(end),
            "grade": item.get("grade") or "",
            "activities": item.get("activities") or "",
        })
    return out


def parse_skills_from_rest(response: dict) -> list[dict]:
    items = _parse_section_items(response, data_key="elements")
    out: list[dict] = []
    for item in items:
        out.append({
            "name": item.get("name") or "",
            "proficiency": item.get("proficiency") or "",
        })
    return out


def parse_certifications_from_rest(response: dict) -> list[dict]:
    items = _parse_section_items(response, data_key="elements")
    out: list[dict] = []
    for item in items:
        out.append({
            "name": item.get("name") or "",
            "issuer": item.get("authority") or item.get("companyName") or "",
            "date": (item.get("issueDate") or {}).get("text", "") if isinstance(item.get("issueDate"), dict) else (item.get("issueDate") or ""),
            "description": item.get("description") or "",
        })
    return out


def parse_projects_from_rest(response: dict) -> list[dict]:
    items = _parse_section_items(response, data_key="elements")
    out: list[dict] = []
    for item in items:
        out.append({
            "name": item.get("title") or "",
            "description": item.get("description") or "",
            "url": (item.get("url") or {}).get("com.linkedin.voyager.common.Url", {}).get("url", "")
                   if isinstance(item.get("url"), dict) else (item.get("url") or ""),
            "start_date": _format_date(item.get("timePeriod", {}).get("startDate") or {}),
            "end_date": _format_date(item.get("timePeriod", {}).get("endDate") or {}),
            "members": [],
        })
    return out


def parse_honors_from_rest(response: dict) -> list[dict]:
    items = _parse_section_items(response, data_key="elements")
    out: list[dict] = []
    for item in items:
        out.append({
            "title": item.get("title") or "",
            "issuer": item.get("issuer") or item.get("companyName") or "",
            "date": (item.get("issueDate") or {}).get("text", "") if isinstance(item.get("issueDate"), dict) else (item.get("issueDate") or ""),
            "description": item.get("description") or "",
        })
    return out


def parse_recommendations_from_rest(response: dict) -> list[dict]:
    items = _parse_section_items(response, data_key="elements")
    out: list[dict] = []
    for item in items:
        out.append({
            "recommender_name": item.get("recommender", {}).get("name", "") if isinstance(item.get("recommender"), dict) else "",
            "recommender_title": item.get("recommender", {}).get("title", "") if isinstance(item.get("recommender"), dict) else "",
            "recommender_company": item.get("recommender", {}).get("company", "") if isinstance(item.get("recommender"), dict) else "",
            "text": item.get("recommendationText") or "",
            "relationship": item.get("relationship") or "",
        })
    return out


def parse_contact_info_from_rest(response: dict) -> dict:
    data = response.get("data") or {}
    return {
        "email": data.get("emailAddress") or "",
        "phone": (data.get("phoneNumbers") or [{}])[0].get("number", "") if data.get("phoneNumbers") else "",
        "twitter": (data.get("twitterHandles") or [{}])[0].get("name", "") if data.get("twitterHandles") else "",
        "website": (data.get("websites") or [{}])[0].get("url", "") if data.get("websites") else "",
        "linkedin": data.get("publicLinkedInProfileUrl") or "",
        "has_contact_link": bool(data.get("emailAddress") or data.get("phoneNumbers")),
    }


# ---- SDUI section parsers (very rough first pass) ----

def parse_sdui_part1_section(response: dict) -> dict:
    """
    Parse a `profileCardsBelowActivityPart1WithoutExp` response into the
    4 sections it covers: education, certifications, projects, volunteer.

    Returns a dict with those four keys, each a list of typed items.
    """
    # The actual shape of an SDUI response is a complex component tree.
    # We don't know its exact keys yet — this stub returns empty sections
    # and is meant to be filled in once captures exist in
    # revapi/research/captures/<vanity>/part-*.json.
    return {
        "education": [],
        "certifications": [],
        "projects": [],
        "volunteer": [],
    }


# ---- Helpers ----

def _format_date(date: dict) -> str:
    """Format a `{month, year}` or `{text}` date dict into a string."""
    if not isinstance(date, dict):
        return ""
    if "text" in date:
        return date["text"]
    parts = []
    if "month" in date and date["month"]:
        parts.append(str(date["month"]))
    if "year" in date and date["year"]:
        parts.append(str(date["year"]))
    return "/".join(parts)
