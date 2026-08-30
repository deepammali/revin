"""
revapi — LinkedIn Voyager/SDUI reverse engineering for the revin scraper.

Public surface:
  revapi.capture    — capture HTTP responses from a Playwright session
  revapi.extractor  — extract ProfileData fields from captured bodies (regex + SLM)
  revapi.slm        — provider-agnostic SLM adapter for fallback extraction
  revapi.api        — Voyager/GraphQL/SDUI API client (low-level, used internally)
  revapi.db         — SQLAlchemy 2.0 persistence (SQLite + Postgres)
  revapi.research   — capture scripts and reference docs (offline tooling)
"""

from .capture import (
    Captures,
    CapturedResponse,
    attach_capture_handlers,
    scroll_to_load,
)
from .extractor import (
    extract_about,
    extract_contact_info,
    extract_education,
    extract_experience,
    extract_header,
    extract_honors,
    extract_profile_data,
    extract_projects,
    extract_skills,
)

__all__ = [
    "Captures",
    "CapturedResponse",
    "attach_capture_handlers",
    "scroll_to_load",
    "extract_about",
    "extract_contact_info",
    "extract_education",
    "extract_experience",
    "extract_header",
    "extract_honors",
    "extract_profile_data",
    "extract_projects",
    "extract_skills",
]
