"""
revapi.api — runtime support for the LinkedIn scraper.

After the capture-based rewrite, this package holds only:
  - `QueryIdRegistry` — DB-backed mapping of GraphQL family -> hash,
    used by the scraper to keep track of sduiid rotation.
  - exception types used by the capture path.

The Voyager / SDUI / RSC parsers and field-map registry are no
longer in this package; they were superseded by `revapi.capture` and
`revapi.extractor`, which read response bodies directly.
"""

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
from .registry import QueryIdRegistry


__all__ = [
    "QueryIdRegistry",
    "AuthError",
    "GraphQLError",
    "NotFoundError",
    "ParseError",
    "RateLimitError",
    "RefreshFailure",
    "SDUIError",
    "VoyagerError",
]
