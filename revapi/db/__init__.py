"""
revapi.db — persistence layer for scraped profiles.

Two backends supported via `make_storage(url)`:
- SQLite:    `sqlite:///<path>`  (development, default)
- Postgres:  `postgresql://...`  (production, optional)

Modules:
- schema.py            : SQLAlchemy 2.0 models (12 tables)
- profile_storage.py   : ProfileStorage interface + factory
- alembic.ini          : Alembic config (read by env.py)
- env.py               : Alembic env, reads DATABASE_URL from env
- migrations/          : Alembic version scripts

The schema is identical across both backends — only the dialect
differences (e.g. JSONB vs TEXT, INTEGER PRIMARY KEY vs BIGSERIAL) are
handled by SQLAlchemy.
"""

from .profile_storage import DBQueryIdRegistry, ProfileStorage, StoredProfile, make_storage
from .schema import (
    Profile,
    ProfileActivity,
    ProfileCertification,
    ProfileEducation,
    ProfileExperience,
    ProfileHonor,
    ProfileProject,
    ProfileRawResponse,
    ProfileRecommendation,
    ProfileSkill,
    QueryIdRegistryRow,
    ScrapeAudit,
)

__all__ = [
    "ProfileStorage",
    "DBQueryIdRegistry",
    "StoredProfile",
    "make_storage",
    "Profile",
    "ProfileActivity",
    "ProfileCertification",
    "ProfileEducation",
    "ProfileExperience",
    "ProfileHonor",
    "ProfileProject",
    "ProfileRawResponse",
    "ProfileRecommendation",
    "ProfileSkill",
    "QueryIdRegistryRow",
    "ScrapeAudit",
]
