"""
Route table: maps a logical route name (e.g. "education") to the
LinkedIn detail URL, the predicted backing endpoint(s), and the match
heuristic used to identify the captured request.

Used by `capture_one.py` to know where to navigate, what to look for in
the captured traffic, and how to label the result.
"""

from __future__ import annotations

from typing import Any


# Each entry has:
#   slug:        the file-safe name (used for output files)
#   path:        the detail path appended to the vanity URL
#   predictions: list of candidate backing endpoints (tried in order to match)
#   match_keys:  substrings that, if present in a captured URL, identify it
#                as the backing call for this route (used in capture_one.py)
#   description: human-readable summary

RouteEntry = dict[str, Any]


ROUTES: dict[str, RouteEntry] = {
    "education": {
        "slug": "details-education",
        "path": "/details/education/",
        "predictions": [
            "GET /voyager/api/identity/profiles/<v>/educations?start=0&count=100",
            "POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsEducation",
        ],
        "match_keys": ["/identity/profiles/", "/educations", "profileDetailsEducation"],
        "description": "Education section detail page",
    },
    "certifications": {
        "slug": "details-certifications",
        "path": "/details/certifications/",
        "predictions": [
            "GET /voyager/api/identity/profiles/<v>/certifications?start=0&count=100",
            "POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsCertifications",
        ],
        "match_keys": ["/identity/profiles/", "/certifications", "profileDetailsCertifications"],
        "description": "Certifications section detail page",
    },
    "projects": {
        "slug": "details-projects",
        "path": "/details/projects/",
        "predictions": [
            "GET /voyager/api/identity/profiles/<v>/projects?start=0&count=100",
            "POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsProjects",
            "ServerRequest com.linkedin.sdui.requests.profile.fetchProjectsSections",
        ],
        "match_keys": ["/identity/profiles/", "/projects", "profileDetailsProjects", "fetchProjectsSections"],
        "description": "Projects section detail page",
    },
    "volunteer": {
        "slug": "details-volunteer",
        "path": "/details/volunteer-experience/",
        "predictions": [
            "GET /voyager/api/identity/profiles/<v>/volunteerExperiences?start=0&count=100",
            "POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsVolunteerExperience",
        ],
        "match_keys": ["/identity/profiles/", "/volunteerExperiences", "profileDetailsVolunteerExperience"],
        "description": "Volunteer experience section detail page",
    },
    "skills": {
        "slug": "details-skills",
        "path": "/details/skills/",
        "predictions": [
            "GET /voyager/api/identity/profiles/<v>/skills?count=100&start=0",
            "GET /voyager/api/graphql?queryId=voyagerIdentityDashProfileSkills.<hash>",
            "POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsSkills",
        ],
        "match_keys": ["/identity/profiles/", "/skills", "profileDetailsSkills", "voyagerIdentityDashProfileSkills"],
        "description": "Skills section detail page",
    },
    "experience": {
        "slug": "details-experience",
        "path": "/details/experience/",
        "predictions": [
            "GET /voyager/api/identity/profiles/<v>/positionGroups?q=profilePositionGroups&start=0&count=100&decorationId=com.linkedin.voyager.dash.deco.identity.profile.PositionGroupWithEntities-43",
            "GET /voyager/api/graphql?queryId=voyagerIdentityDashProfilePositionGroups.<hash>",
            "POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsExperience",
        ],
        "match_keys": ["/identity/profiles/", "/positionGroups", "profileDetailsExperience", "voyagerIdentityDashProfilePositionGroups"],
        "description": "Experience section detail page",
    },
    "honors": {
        "slug": "details-honors",
        "path": "/details/honors/",
        "predictions": [
            "GET /voyager/api/identity/profiles/<v>/honors?start=0&count=100",
            "POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsHonors",
        ],
        "match_keys": ["/identity/profiles/", "/honors", "profileDetailsHonors"],
        "description": "Honors & Awards section detail page",
    },
    "languages": {
        "slug": "details-languages",
        "path": "/details/languages/",
        "predictions": [
            "GET /voyager/api/identity/profiles/<v>/languages?start=0&count=100",
            "POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsLanguages",
        ],
        "match_keys": ["/identity/profiles/", "/languages", "profileDetailsLanguages"],
        "description": "Languages section detail page",
    },
    "recommendations": {
        "slug": "details-recommendations",
        "path": "/details/recommendations/",
        "predictions": [
            "GET /voyager/api/identity/profiles/<v>/recommendations?start=0&count=100&q=receivedRecommendations",
            "GET /voyager/api/graphql?queryId=voyagerIdentityDashProfileRecommendations.<hash>",
            "POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsRecommendations",
        ],
        "match_keys": ["/identity/profiles/", "/recommendations", "profileDetailsRecommendations", "voyagerIdentityDashProfileRecommendations"],
        "description": "Recommendations section detail page",
    },
    "about": {
        "slug": "details-about",
        "path": "/details/about/",
        "predictions": [
            "GET /voyager/api/graphql?queryId=voyagerIdentityDashProfileSummary.<hash>",
            "GET /voyager/api/identity/profiles/<v>/summary",
            "POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsAbout",
        ],
        "match_keys": ["voyagerIdentityDashProfileSummary", "/summary", "profileDetailsAbout"],
        "description": "About section detail page",
    },
    "featured": {
        "slug": "details-featured",
        "path": "/details/featured/",
        "predictions": [
            "POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsFeatured",
            "GET /voyager/api/graphql?queryId=voyagerIdentityDashProfileFeatured.<hash>",
            "GET /voyager/api/identity/profiles/<v>/featured?start=0&count=100",
        ],
        "match_keys": ["profileDetailsFeatured", "voyagerIdentityDashProfileFeatured", "/featured"],
        "description": "Featured section detail page",
    },
    "activities-recent": {
        "slug": "details-activities-recent",
        "path": "/details/activities/recent/",
        "predictions": [
            "GET /voyager/api/graphql?queryId=voyagerFeedDashProfileUpdates.20c70fe0314184158516a7ec004c0408",
            "GET /voyager/api/feed/updates?profileId=<id>&q=memberShareFeed",
            "POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsActivity",
        ],
        "match_keys": ["voyagerFeedDashProfileUpdates", "/feed/updates", "profileDetailsActivity", "profileCardsActivity"],
        "description": "Recent activity detail page",
    },
    "contact-info": {
        "slug": "overlay-contact-info",
        "path": "/overlay/contact-info/",
        "predictions": [
            "GET /voyager/api/identity/profiles/<v>/profileContactInfo",
            "GET /voyager/api/graphql?queryId=voyagerIdentityDashProfileContactInfo.<hash>",
        ],
        "match_keys": ["/identity/profiles/", "/profileContactInfo", "voyagerIdentityDashProfileContactInfo"],
        "description": "Contact info overlay",
    },
}


# Warmup routes — captured first to validate the session and to harvest
# the top card / GlobalNav / Part 1 / Part 5 / Activity-shell data.
WARMUP_ROUTES: dict[str, RouteEntry] = {
    "main-profile": {
        "slug": "warmup-main-profile",
        "path": "/",
        "predictions": [
            "GET /voyager/api/graphql?queryId=voyagerFeedDashGlobalNavs.5e79c576bb420351fa8ff438d86b2c31",
            "POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileCardsAboveActivity",
            "POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileCardsBelowActivityPart1WithoutExp",
            "POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileCardsBelowActivityPart5",
        ],
        "match_keys": ["voyagerFeedDashGlobalNavs", "profileCardsAboveActivity", "profileCardsBelowActivity"],
        "description": "Warmup: visit the main profile page to verify session + harvest top-level components",
    },
    "recent-activity": {
        "slug": "warmup-recent-activity",
        "path": "/recent-activity/",
        "predictions": [
            "POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileCardsActivity",
            "ServerRequest com.linkedin.sdui.requests.profile.loadMainProfileActivityComments",
        ],
        "match_keys": ["profileCardsActivity", "loadMainProfileActivityComments"],
        "description": "Warmup: visit the recent-activity composite to harvest the activity shell",
    },
}


# Part-component probes (used by `probe_components.py`)
PART_PROBES: dict[str, str] = {
    "profileCardsAboveActivity": "com.linkedin.sdui.generated.profile.dsl.impl.profileCardsAboveActivity",
    "profileCardsBelowActivityPart1WithExp": "com.linkedin.sdui.generated.profile.dsl.impl.profileCardsBelowActivityPart1WithExp",
    "profileCardsBelowActivityPart2": "com.linkedin.sdui.generated.profile.dsl.impl.profileCardsBelowActivityPart2",
    "profileCardsBelowActivityPart3": "com.linkedin.sdui.generated.profile.dsl.impl.profileCardsBelowActivityPart3",
    "profileCardsBelowActivityPart4": "com.linkedin.sdui.generated.profile.dsl.impl.profileCardsBelowActivityPart4",
    "profileCardsBelowActivityPart6": "com.linkedin.sdui.generated.profile.dsl.impl.profileCardsBelowActivityPart6",
}


def build_url(vanity: str, path: str) -> str:
    return f"https://www.linkedin.com/in/{vanity}/{path.lstrip('/')}"


def all_routes() -> list[tuple[str, RouteEntry]]:
    """Return detail routes as (name, entry) pairs in stable order."""
    return list(ROUTES.items())


def all_warmups() -> list[tuple[str, RouteEntry]]:
    return list(WARMUP_ROUTES.items())


def lookup(name: str) -> RouteEntry | None:
    if name in ROUTES:
        return ROUTES[name]
    if name in WARMUP_ROUTES:
        return WARMUP_ROUTES[name]
    return None
