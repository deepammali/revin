"""
Field-strategy registry.

This is the runtime equivalent of `revapi/research/field-to-endpoint-map.md`.

`FIELDS` is a list of `FieldStrategy` objects, each one encoding:

- `name`         : the ProfileData field path (e.g. "header.name")
- `api_strategies`: ordered list of `(call, parse)` pairs to try in order
- `dom_fallback` : the existing DOM extractor function (if any)
- `apply`        : how to put the parsed value into `ProfileData`

The `LinkedInScraper.scrape_profile()` loops over `FIELDS`, trying each
strategy in order. If all API strategies fail, the DOM fallback runs.

IMPORTANT (2026-08):
LinkedIn has migrated from Voyager REST to RSC streaming for the
profile detail pages. The legacy Voyager endpoints return 307 redirects
to RSC URLs, and the new payload format is React Server Components
(complex line-based protocol with $L lazy references and component
hashes). The API strategies below will return errors against the
current live LinkedIn.

To bring the API layer back online, the `parse_*` functions in
`parsers.py` need to be replaced with RSC-aware decoders. See
`revapi/api/rsc_decoder.py` for a small starting point. The DOM
fallback (in `engine/scraper/extractors/*.py`) also needs updating
since the LinkedIn profile layout has changed (e.g. `section h2` is
the new selector pattern, not `h1.top-card-layout__title`).

Until both are done, the only working path is `LinkedInScraper` (the
DOM-only scraper) — see `engine/main.py scrape` for the CLI command.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Callable, List, Optional, Tuple

from . import endpoints, graphql, parsers, sdui
from .exceptions import AuthError, NotFoundError, RateLimitError, VoyagerError
from .refresh import handle_403


logger = logging.getLogger(__name__)


# Type aliases

CallFn = Callable[["VoyagerClient", "QueryIdRegistry", str], dict]
"""A function that takes a VoyagerClient, the registry, and a vanity, returns the raw response dict."""

ParseFn = Callable[[dict], Any]
"""Takes the response dict, returns the typed value for the field."""

StrategyPair = Tuple[CallFn, ParseFn]
"""One (call, parse) pair in the strategy list."""

DomFallbackFn = Callable[[Any, "ProfileData", str], None]
"""DOM fallback signature: (page, profile, vanity) -> None. Mutates profile in place."""

ApplyFn = Callable[[Any, "ProfileData"], None]
"""ApplyFn signature: (parsed_value, profile) -> None. Mutates profile in place."""


@dataclass
class FieldStrategy:
    name: str
    api_strategies: List[StrategyPair]
    dom_fallback: Optional[DomFallbackFn]
    apply: ApplyFn
    requires: List[str] = field(default_factory=list)
    """Other field names that must be fetched first (e.g. experience needs
    member_id resolved first)."""


# ---- Strategies: (call, parse) pairs ----
# These are the "atomic" building blocks. Each one knows how to call
# one endpoint and parse its response.

def _call_full_profile_graphql(client: Any, registry: Any, vanity: str) -> dict:
    """GraphQL `voyagerIdentityDashProfiles.*` — verified hashes from docs/23."""
    return graphql.graphql_call(
        client, registry, "profile",
        variables={"memberIdentity": vanity, "vanityName": vanity, "locale": "en_US"},
        known_query_ids=graphql.verified_query_ids_for("voyagerIdentityDashProfiles"),
    )


def _call_full_profile_components_graphql(client: Any, registry: Any, vanity: str) -> dict:
    return graphql.graphql_call(
        client, registry, "profile_components",
        variables={"vanityName": vanity, "profileUrn": f"urn:li:fsd_profile:{vanity}"},
    )


def _call_full_profile_cards_graphql(client: Any, registry: Any, vanity: str) -> dict:
    return graphql.graphql_call(
        client, registry, "profile_cards",
        variables={"vanityName": vanity},
    )


def _call_full_profile_dash_rest(client: Any, registry: Any, vanity: str) -> dict:
    return client.get_voyager(endpoints.path_full_profile(vanity))


def _call_profile_view_legacy_rest(client: Any, registry: Any, vanity: str) -> dict:
    return client.get_voyager(endpoints.path_profile_view_legacy(vanity))


def _call_skills_rest(client: Any, registry: Any, vanity: str) -> dict:
    return client.get_voyager(endpoints.path_skills(vanity))


def _call_skills_graphql(client: Any, registry: Any, vanity: str) -> dict:
    return graphql.graphql_call(
        client, registry, "profile_skills",
        variables={"profileUrn": f"urn:li:fsd_profile:{vanity}"},
    )


def _call_educations_rest(client: Any, registry: Any, vanity: str) -> dict:
    return client.get_voyager(endpoints.path_educations(vanity))


def _call_educations_graphql(client: Any, registry: Any, vanity: str) -> dict:
    return graphql.graphql_call(
        client, registry, "profile_educations",
        variables={"profileUrn": f"urn:li:fsd_profile:{vanity}"},
    )


def _call_position_groups_rest(client: Any, registry: Any, vanity: str) -> dict:
    return client.get_voyager(endpoints.path_position_groups(vanity))


def _call_position_groups_graphql(client: Any, registry: Any, vanity: str) -> dict:
    return graphql.graphql_call(
        client, registry, "profile_position_groups",
        variables={"profileUrn": f"urn:li:fsd_profile:{vanity}"},
    )


def _call_certifications_rest(client: Any, registry: Any, vanity: str) -> dict:
    return client.get_voyager(endpoints.path_certifications(vanity))


def _call_projects_rest(client: Any, registry: Any, vanity: str) -> dict:
    return client.get_voyager(endpoints.path_projects(vanity))


def _call_honors_rest(client: Any, registry: Any, vanity: str) -> dict:
    return client.get_voyager(endpoints.path_honors(vanity))


def _call_recommendations_rest(client: Any, registry: Any, vanity: str) -> dict:
    return client.get_voyager(endpoints.path_recommendations(vanity))


def _call_contact_info_rest(client: Any, registry: Any, vanity: str) -> dict:
    return client.get_voyager(endpoints.path_contact_info(vanity))


def _call_contact_info_graphql(client: Any, registry: Any, vanity: str) -> dict:
    return graphql.graphql_call(
        client, registry, "profile_contact_info",
        variables={"profileUrn": f"urn:li:fsd_profile:{vanity}"},
    )


def _call_summary_graphql(client: Any, registry: Any, vanity: str) -> dict:
    return graphql.graphql_call(
        client, registry, "profile_summary",
        variables={"profileUrn": f"urn:li:fsd_profile:{vanity}", "locale": "en_US"},
    )


def _call_summary_rest(client: Any, registry: Any, vanity: str) -> dict:
    return client.get_voyager(endpoints.path_full_profile(vanity))


# SDUI Part 1 — covers Education, Certifications, Projects, Volunteer in one call.
def _call_sdui_part1(client: Any, registry: Any, vanity: str) -> dict:
    return sdui.sdui_profile_component(
        client,
        "com.linkedin.sdui.generated.profile.dsl.impl.profileCardsBelowActivityPart1WithoutExp",
        vanity=vanity,
    )


def _call_sdui_part5(client: Any, registry: Any, vanity: str) -> dict:
    return sdui.sdui_profile_component(
        client,
        "com.linkedin.sdui.generated.profile.dsl.impl.profileCardsBelowActivityPart5",
        vanity=vanity,
    )


def _call_sdui_above_activity(client: Any, registry: Any, vanity: str) -> dict:
    return sdui.sdui_profile_component(
        client,
        "com.linkedin.sdui.generated.profile.dsl.impl.profileCardsAboveActivity",
        vanity=vanity,
    )


# Parsers
def _parse_name(r: dict) -> str: return parsers.parse_name_from_graphql(r)
def _parse_headline(r: dict) -> str: return parsers.parse_headline_from_graphql(r)
def _parse_location(r: dict) -> str: return parsers.parse_location_from_graphql(r)
def _parse_picture(r: dict) -> str: return parsers.parse_profile_picture_url_from_graphql(r)
def _parse_conn_count(r: dict) -> int: return parsers.parse_connection_count_from_graphql(r) or 0
def _parse_follower_count(r: dict) -> int: return parsers.parse_follower_count_from_graphql(r) or 0
def _parse_about(r: dict) -> str: return parsers.parse_about_from_graphql(r) or parsers.parse_about_from_rest(r)
def _parse_about_rest(r: dict) -> str: return parsers.parse_about_from_rest(r)
def _parse_experience(r: dict) -> list: return parsers.parse_experience_from_rest(r)
def _parse_education(r: dict) -> list: return parsers.parse_education_from_rest(r)
def _parse_skills(r: dict) -> list: return parsers.parse_skills_from_rest(r)
def _parse_certs(r: dict) -> list: return parsers.parse_certifications_from_rest(r)
def _parse_projects(r: dict) -> list: return parsers.parse_projects_from_rest(r)
def _parse_honors(r: dict) -> list: return parsers.parse_honors_from_rest(r)
def _parse_recs(r: dict) -> list: return parsers.parse_recommendations_from_rest(r)
def _parse_contact(r: dict) -> dict: return parsers.parse_contact_info_from_rest(r)


# ---- Apply functions ----
# Each one mutates `ProfileData` with the parsed value.

def _apply_header_str(field: str):
    def apply(value: Any, profile: Any) -> None:
        setattr(profile.header, field, value or "")
    return apply


def _apply_about(value: Any, profile: Any) -> None:
    profile.about = value or ""


def _apply_experience(value: Any, profile: Any) -> None:
    from scraper.models import ExperienceItem
    profile.experience = [ExperienceItem(**item) for item in (value or [])]


def _apply_education(value: Any, profile: Any) -> None:
    from scraper.models import EducationItem
    profile.education = [EducationItem(**item) for item in (value or [])]


def _apply_skills(value: Any, profile: Any) -> None:
    from scraper.models import SkillItem
    profile.skills = [SkillItem(**item) for item in (value or [])]


def _apply_certifications(value: Any, profile: Any) -> None:
    from scraper.models import Honor  # certifications and honors share the same shape
    profile.honors = [Honor(**item) for item in (value or [])]


def _apply_projects(value: Any, profile: Any) -> None:
    from scraper.models import Project
    profile.projects = [Project(**item) for item in (value or [])]


def _apply_honors(value: Any, profile: Any) -> None:
    from scraper.models import Honor
    profile.honors = [Honor(**item) for item in (value or [])]


def _apply_recs(value: Any, profile: Any) -> None:
    from scraper.models import Recommendation
    profile.recommendations = [Recommendation(**item) for item in (value or [])]


def _apply_contact(value: Any, profile: Any) -> None:
    from scraper.models import ContactInfo
    if isinstance(value, dict):
        profile.contact_info = ContactInfo(**value)


# ---- DOM fallback functions (lazy-imported to avoid circular deps) ----

def _dom_extract_header(page: Any, profile: Any, vanity: str) -> None:
    from scraper.extractors import extract_header
    extract_header(page, profile)


def _dom_extract_about(page: Any, profile: Any, vanity: str) -> None:
    from scraper.extractors import extract_about
    extract_about(page, profile)


def _dom_extract_experience(page: Any, profile: Any, vanity: str) -> None:
    from scraper.extractors import extract_experience
    extract_experience(page, profile)


def _dom_extract_education(page: Any, profile: Any, vanity: str) -> None:
    from scraper.extractors import extract_education
    extract_education(page, profile)


def _dom_extract_skills(page: Any, profile: Any, vanity: str) -> None:
    from scraper.extractors import extract_skills
    extract_skills(page, profile)


def _dom_extract_recs(page: Any, profile: Any, vanity: str) -> None:
    from scraper.extractors import extract_recommendations
    extract_recommendations(page, profile)


def _dom_extract_projects(page: Any, profile: Any, vanity: str) -> None:
    from scraper.extractors import extract_projects
    extract_projects(page, profile)


def _dom_extract_honors(page: Any, profile: Any, vanity: str) -> None:
    from scraper.extractors import extract_honors
    extract_honors(page, profile)


def _dom_extract_contact(page: Any, profile: Any, vanity: str) -> None:
    from scraper.extractors import extract_contact_info
    extract_contact_info(page, profile)


def _dom_extract_picture(page: Any, profile: Any, vanity: str) -> None:
    from scraper.extractors import extract_profile_picture
    extract_profile_picture(page, profile)


def _no_dom_fallback(page: Any, profile: Any, vanity: str) -> None:
    """Used for fields with no DOM extractor (e.g. connection_count)."""
    profile.metadata.warnings.append("no DOM fallback for this field")


# ---- The registry ----

FIELDS: List[FieldStrategy] = [
    FieldStrategy(
        name="header.name",
        api_strategies=[
            (_call_full_profile_graphql, _parse_name),
            (_call_full_profile_components_graphql, _parse_name),
            (_call_full_profile_dash_rest, _parse_name),
            (_call_profile_view_legacy_rest, _parse_name),
        ],
        dom_fallback=_dom_extract_header,
        apply=_apply_header_str("name"),
    ),
    FieldStrategy(
        name="header.headline",
        api_strategies=[
            (_call_full_profile_graphql, _parse_headline),
            (_call_full_profile_components_graphql, _parse_headline),
            (_call_full_profile_dash_rest, _parse_headline),
        ],
        dom_fallback=_dom_extract_header,
        apply=_apply_header_str("headline"),
    ),
    FieldStrategy(
        name="header.location",
        api_strategies=[
            (_call_full_profile_graphql, _parse_location),
            (_call_full_profile_dash_rest, _parse_location),
        ],
        dom_fallback=_dom_extract_header,
        apply=_apply_header_str("location"),
    ),
    FieldStrategy(
        name="header.profile_picture_url",
        api_strategies=[
            (_call_full_profile_graphql, _parse_picture),
            (_call_full_profile_dash_rest, _parse_picture),
        ],
        dom_fallback=_dom_extract_picture,
        apply=_apply_header_str("profile_picture_url"),
    ),
    FieldStrategy(
        name="header.connection_count",
        api_strategies=[
            (_call_full_profile_graphql, _parse_conn_count),
            (_call_full_profile_dash_rest, _parse_conn_count),
        ],
        dom_fallback=_no_dom_fallback,
        apply=lambda v, p: setattr(p.header, "connection_count", v),
    ),
    FieldStrategy(
        name="header.follower_count",
        api_strategies=[
            (_call_full_profile_graphql, _parse_follower_count),
            (_call_full_profile_dash_rest, _parse_follower_count),
        ],
        dom_fallback=_no_dom_fallback,
        apply=lambda v, p: setattr(p.header, "follower_count", v),
    ),
    FieldStrategy(
        name="about",
        api_strategies=[
            (_call_full_profile_graphql, _parse_about),
            (_call_summary_graphql, _parse_about),
            (_call_full_profile_dash_rest, _parse_about_rest),
        ],
        dom_fallback=_dom_extract_about,
        apply=_apply_about,
    ),
    FieldStrategy(
        name="experience",
        api_strategies=[
            (_call_position_groups_rest, _parse_experience),
            (_call_position_groups_graphql, _parse_experience),
        ],
        dom_fallback=_dom_extract_experience,
        apply=_apply_experience,
    ),
    FieldStrategy(
        name="education",
        api_strategies=[
            (_call_educations_rest, _parse_education),
            (_call_educations_graphql, _parse_education),
        ],
        dom_fallback=_dom_extract_education,
        apply=_apply_education,
    ),
    FieldStrategy(
        name="skills",
        api_strategies=[
            (_call_skills_rest, _parse_skills),
            (_call_skills_graphql, _parse_skills),
        ],
        dom_fallback=_dom_extract_skills,
        apply=_apply_skills,
    ),
    FieldStrategy(
        name="certifications",
        api_strategies=[
            (_call_certifications_rest, _parse_certs),
        ],
        dom_fallback=None,
        apply=_apply_certifications,
    ),
    FieldStrategy(
        name="projects",
        api_strategies=[
            (_call_projects_rest, _parse_projects),
        ],
        dom_fallback=_dom_extract_projects,
        apply=_apply_projects,
    ),
    FieldStrategy(
        name="honors",
        api_strategies=[
            (_call_honors_rest, _parse_honors),
        ],
        dom_fallback=_dom_extract_honors,
        apply=_apply_honors,
    ),
    FieldStrategy(
        name="recommendations",
        api_strategies=[
            (_call_recommendations_rest, _parse_recs),
        ],
        dom_fallback=_dom_extract_recs,
        apply=_apply_recs,
    ),
    FieldStrategy(
        name="contact_info",
        api_strategies=[
            (_call_contact_info_rest, _parse_contact),
            (_call_contact_info_graphql, _parse_contact),
        ],
        dom_fallback=_dom_extract_contact,
        apply=_apply_contact,
    ),
]


def fetch_field(
    client: Any,
    registry: Any,
    page: Any,
    strategy: FieldStrategy,
    vanity: str,
    profile: Any,
    *,
    refresh_403: bool = True,
) -> bool:
    """
    Try each API strategy in order. On 403/404, optionally refresh the
    queryId via `handle_403` and retry. On any other failure, fall back
    to the DOM extractor.

    Returns True if at least one strategy succeeded (or the DOM fallback
    ran), False if the field is silently skipped.
    """
    last_err: Optional[Exception] = None
    for call, parse in strategy.api_strategies:
        try:
            response = call(client, registry, vanity)
            value = parse(response)
            strategy.apply(value, profile)
            profile.mark_field_extracted(strategy.name)
            return True
        except (AuthError, NotFoundError) as e:
            last_err = e
            if refresh_403 and isinstance(e, (AuthError, NotFoundError)):
                # Try to refresh and retry. We don't know the family
                # for sure, so try the most likely one based on the call.
                family = _guess_family_for_call(call, vanity)
                if family:
                    try:
                        from .refresh import handle_queryid_error
                        new_qid = handle_queryid_error(
                            client, registry, family=family,
                            navigate_url=client.url_for_vanity(vanity, "/"),
                        )
                        # Retry the same call. The call functions look
                        # up the queryId from the registry each time, so
                        # the new hash will be used automatically.
                        response = call(client, registry, vanity)
                        value = parse(response)
                        strategy.apply(value, profile)
                        profile.mark_field_extracted(strategy.name)
                        return True
                    except Exception as refresh_err:
                        logger.warning(
                            f"refresh failed for {strategy.name}: {refresh_err}"
                        )
                        # Fall through to the next strategy
                        continue
        except (RateLimitError, VoyagerError) as e:
            last_err = e
            continue

    if last_err:
        profile.add_warning(f"api strategies failed for {strategy.name}: {last_err}")

    if strategy.dom_fallback is not None:
        try:
            strategy.dom_fallback(page, profile, vanity)
            profile.mark_field_extracted(strategy.name)
            return True
        except Exception as e:
            profile.add_warning(f"dom fallback failed for {strategy.name}: {e}")
    return False


def _guess_family_for_call(call: Callable, vanity: str) -> Optional[str]:
    """Best-effort guess at the GraphQL family based on the call function."""
    name = getattr(call, "__name__", "")
    if "components" in name: return "voyagerIdentityDashProfileComponents"
    if "cards" in name: return "voyagerIdentityDashProfileCards"
    if "skills" in name: return "voyagerIdentityDashProfileSkills"
    if "educations" in name: return "voyagerIdentityDashProfileEducations"
    if "position_groups" in name: return "voyagerIdentityDashProfilePositionGroups"
    if "summary" in name: return "voyagerIdentityDashProfileSummary"
    if "contact_info" in name: return "voyagerIdentityDashProfileContactInfo"
    if "profile" in name: return "voyagerIdentityDashProfiles"
    return None
