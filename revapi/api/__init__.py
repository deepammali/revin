"""
revapi.api — runtime API client for LinkedIn Voyager REST, GraphQL, and SDUI.

This package is the runtime counterpart to `revapi.research/`. It
implements the strategies documented in
`revapi/research/field-to-endpoint-map.md` and provides:

- `VoyagerClient`     — the HTTP wrapper (REST + GraphQL + SDUI)
- `QueryIdRegistry`   — DB-backed queryId cache with auto-refresh
- `FieldStrategy`     — a per-field strategy (call, parse, fallback)
- `FIELDS`            — the registry of all known fields
- `fetch_field`       — runs a single field's strategies with refresh + fallback
- `refresh`           — auto-refresh on 403/404
- `parsers`           — Voyager/GraphQL/SDUI → ProfileData values

Plus exception types in `exceptions.py`.
"""

from .client import VoyagerClient
from .endpoints import GRAPHQL_FAMILIES
from .exceptions import (
    AuthError,
    GraphQLError,
    NotFoundError,
    ParseError,
    RateLimitError,
    RefreshFailure,
    SDUIError,
    VoyagerError,
)
from .field_map import FIELDS, FieldStrategy, fetch_field
from .registry import QueryIdRegistry
from . import parsers, refresh


__all__ = [
    "VoyagerClient",
    "QueryIdRegistry",
    "FieldStrategy",
    "FIELDS",
    "fetch_field",
    "GRAPHQL_FAMILIES",
    "parsers",
    "refresh",
    "AuthError",
    "GraphQLError",
    "NotFoundError",
    "ParseError",
    "RateLimitError",
    "RefreshFailure",
    "SDUIError",
    "VoyagerError",
]
