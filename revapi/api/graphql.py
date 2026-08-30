"""
High-level Voyager GraphQL invocation.

Combines a family name (looked up in QueryIdRegistry) with the variables
dict to make a `client.graphql()` call. The result is the `data` field
of the response (with `included[]` flattened in for convenience).
"""

from __future__ import annotations

from typing import Any, Optional

from . import endpoints
from .exceptions import GraphQLError, NotFoundError
from .registry import QueryIdRegistry


def graphql_call(
    client: Any,
    registry: QueryIdRegistry,
    family_key: str,
    *,
    variables: Optional[dict] = None,
    known_query_ids: Optional[list[str]] = None,
) -> dict:
    """
    Look up a queryId by family, then make the GraphQL call.

    `family_key` is a key into `endpoints.GRAPHQL_FAMILIES`
    (e.g. `"profile_summary"`).

    `known_query_ids` is an optional explicit list of full queryIds
    (e.g. `["voyagerIdentityDashProfiles.b5c27c04...", "..."]`) to try
    in order if the registry doesn't have one. This is the auto-refresh
    fallback: when the registry has no entry yet, the known-good list
    from the research captures is used.

    Raises:
        NotFoundError: if no queryId is known for this family.
        GraphQLError: on 200 with `data.errors[]`.
    """
    family = endpoints.GRAPHQL_FAMILIES[family_key]
    qid = registry.get(family) if registry else None
    candidates = [qid] if qid else []
    if known_query_ids:
        candidates.extend(qid_ for qid_ in known_query_ids if qid_ not in candidates)
    if not candidates:
        raise NotFoundError(f"No known queryId for family {family!r} (key={family_key!r})")

    last_err: Optional[Exception] = None
    for candidate in candidates:
        try:
            response = client.graphql(candidate, variables=variables or {})
        except GraphQLError as e:
            # GraphQL-level errors are version-specific; some hashes may
            # not support this exact variable set. Try the next candidate.
            last_err = e
            continue
        # Stash the candidate that worked so the refresh path can update
        # the registry.
        response["_query_id_used"] = candidate
        return response
    # All candidates failed at the GraphQL level
    raise GraphQLError(
        f"All queryId candidates for {family!r} returned errors",
        errors=last_err.errors if isinstance(last_err, GraphQLError) else None,
    )


# Verified-live queryIds from `mguttmann/docs/23-READ-DISCOVERY.md`.
# These are seed values: the QueryIdRegistry may override them once it
# has a fresh capture. They're also the fallback when the registry is
# empty (e.g. fresh DB with no `load()` call yet).

VERIFIED_QUERY_IDS: dict[str, list[str]] = {
    "voyagerIdentityDashProfiles": [
        "voyagerIdentityDashProfiles.b5c27c04968c409fc0ed3546575b9b7a",
        "voyagerIdentityDashProfiles.da93c92bffce3da586a992376e42a305",
        "voyagerIdentityDashProfiles.e9b0809465a07db1f02e70a82d455e10",
    ],
    "voyagerFeedDashGlobalNavs": [
        "voyagerFeedDashGlobalNavs.5e79c576bb420351fa8ff438d86b2c31",
    ],
    "voyagerFeedDashProfileUpdates": [
        "voyagerFeedDashProfileUpdates.20c70fe0314184158516a7ec004c0408",
    ],
    "voyagerFeedDashMainFeed": [
        "voyagerFeedDashMainFeed.5c6157cdad2a34970e85f40c8f93ca2b",
    ],
    "voyagerFeedDashIdentityModule": [
        "voyagerFeedDashIdentityModule.803fe19f843a4d461478049f70d7babd",
    ],
    "voyagerOrganizationDashCompanies": [
        "voyagerOrganizationDashCompanies.2fce873504d824e22294f312f718b4c7",
    ],
    "voyagerJobsDashJobsFeed": [
        "voyagerJobsDashJobsFeed.8b4a94e0e9d8395f1e7482987dd2f815",
        "voyagerJobsDashJobsFeed.711cec89dd87dcf89df6a9d6e7ab5682",
    ],
    "voyagerDashMySettings": [
        "voyagerDashMySettings.8fdc6cac2e41f88f83e8d17dc78ac26c",
    ],
    "voyagerMessagingDashMessagingSettings": [
        "voyagerMessagingDashMessagingSettings.a555e413ad439d1d3f58ceef31ff0728",
    ],
    "voyagerJobsDashJobSeekerPreferences": [
        "voyagerJobsDashJobSeekerPreferences.53d4a0b454b82ce339abf8afc2c65190",
    ],
    "voyagerPremiumDashFeatureAccess": [
        "voyagerPremiumDashFeatureAccess.c87b20dac35795f9920f2a8072fd7af5",
    ],
    "messengerConversations": [
        "messengerConversations.0d5e6781bbee71c3e51c8843c6519f48",
    ],
    "messengerMailboxCounts": [
        "messengerMailboxCounts.fc528a5a81a76dff212a4a3d2d48e84b",
    ],
}


def verified_query_ids_for(family: str) -> list[str]:
    return list(VERIFIED_QUERY_IDS.get(family, []))
