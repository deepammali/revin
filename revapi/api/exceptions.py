"""
Exceptions raised by the revapi.api runtime layer.
"""

from __future__ import annotations

from typing import Any, Optional


class VoyagerError(Exception):
    """Base class for all revapi.api errors."""

    def __init__(self, message: str, *, status: Optional[int] = None,
                 endpoint: Optional[str] = None, response: Any = None) -> None:
        super().__init__(message)
        self.status = status
        self.endpoint = endpoint
        self.response = response


class AuthError(VoyagerError):
    """403, csrf-token rejected, or session expired."""


class NotFoundError(VoyagerError):
    """404 — endpoint or queryId is gone."""


class RateLimitError(VoyagerError):
    """429 — back off and retry later."""


class GraphQLError(VoyagerError):
    """HTTP 200 with `data.errors[]` populated."""

    def __init__(self, message: str, *, errors: Any = None, **kw: Any) -> None:
        super().__init__(message, **kw)
        self.errors = errors


class SDUIError(VoyagerError):
    """SDUI component request failed."""


class ParseError(VoyagerError):
    """Response body could not be parsed into the expected shape."""


class RefreshFailure(VoyagerError):
    """Auto-refresh tried to recover a queryId but the new attempt also failed."""
