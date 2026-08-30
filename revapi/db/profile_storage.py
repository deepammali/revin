"""
ProfileStorage — DB-agnostic persistence for scraped profiles.

Two backends are supported via `make_storage(url)`:
- SQLite:    `sqlite:///<path>`  or  `sqlite:///:memory:`
- Postgres:  `postgresql://...`  or  `postgres://...`

Both implement the same `ProfileStorage` interface.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import and_, delete, func, or_, select, String
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from .schema import (
    Base,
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
    create_all,
    make_engine,
    now_utc,
)


logger = logging.getLogger(__name__)


# ---- Public factory ----

def make_storage(url: str, *, echo: bool = False) -> "ProfileStorage":
    """
    Build a `ProfileStorage` from a database URL.

    Args:
        url:  `sqlite:///<path>`  or  `postgresql://...`
        echo:  SQLAlchemy echo flag (debug only)

    Returns:
        A `ProfileStorage` instance with `.engine`, `.session_factory`,
        and the standard save/get/list methods.
    """
    engine = make_engine(url, echo=echo)
    create_all(engine)
    return ProfileStorage(engine)


# ---- Backwards-compat shim ----

@dataclass
class StoredProfile:
    """Dataclass shape used by the old `engine.scraper.storage.ProfileStorage`.

    Provides the same attribute names and a `to_dict()` method so the
    web app and CLI can keep working without code changes.
    """
    vanity: str
    profile_url: str
    header: dict
    about: str
    experience: list
    education: list
    skills: list
    certifications: list
    recommendations: list
    projects: list
    honors: list
    contact_info: dict
    activities: list
    scrape_status: str
    scrape_warnings: list
    scrape_duration_ms: int
    scrape_count: int
    last_scraped_at: str
    updated_at: str
    raw_json: Optional[dict] = None

    @property
    def id(self) -> str:
        """Alias for `vanity` — old code used `id`."""
        return self.vanity

    @property
    def slug(self) -> str:
        return self.vanity

    @property
    def name(self) -> str:
        h = self.header or {}
        return h.get("name", "")

    @property
    def headline(self) -> str:
        h = self.header or {}
        return h.get("headline", "")

    @property
    def location(self) -> str:
        h = self.header or {}
        return h.get("location", "")

    @property
    def profile_picture_url(self) -> str:
        h = self.header or {}
        return h.get("profile_picture_url", "")

    @property
    def scraped_at(self) -> str:
        return self.last_scraped_at

    @property
    def status(self) -> str:
        return self.scrape_status

    def to_dict(self) -> dict:
        return {
            "id": self.vanity,
            "vanity": self.vanity,
            "slug": self.vanity,
            "profile_url": self.profile_url,
            "header": self.header,
            "name": self.name,
            "headline": self.headline,
            "location": self.location,
            "profile_picture_url": self.profile_picture_url,
            "about": self.about,
            "experience": self.experience,
            "education": self.education,
            "skills": self.skills,
            "recommendations": self.recommendations,
            "projects": self.projects,
            "honors": self.honors,
            "contact_info": self.contact_info,
            "activities": self.activities,
            "status": self.scrape_status,
            "scrape_status": self.scrape_status,
            "extracted_fields": [],
            "warnings": self.scrape_warnings,
            "scrape_warnings": self.scrape_warnings,
            "scrape_duration_ms": self.scrape_duration_ms,
            "scrape_count": self.scrape_count,
            "scraped_at": self.last_scraped_at,
            "last_scraped_at": self.last_scraped_at,
            "updated_at": self.updated_at,
        }


# ---- Implementation ----

class ProfileStorage:
    """
    SQLAlchemy 2.0-based storage. Works against both SQLite and Postgres
    with the same interface.
    """

    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self.session_factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)

    # -- Profiles (writes) --

    def upsert_profile(
        self,
        *,
        vanity: str,
        canonical_url: str,
        header: dict,
        about: str,
        connection_count: Optional[int],
        follower_count: Optional[int],
        scrape_status: str,
        scrape_warnings: list,
        raw_json: Optional[dict] = None,
    ) -> None:
        """Insert or update the `profiles` row. Does not touch child tables."""
        with self.session_factory() as session:
            existing = session.get(Profile, vanity)
            if existing is None:
                row = Profile(
                    vanity=vanity,
                    canonical_url=canonical_url,
                    header=header,
                    about=about,
                    connection_count=connection_count,
                    follower_count=follower_count,
                    scrape_status=scrape_status,
                    scrape_warnings=scrape_warnings,
                    raw_json=raw_json,
                    last_scraped_at=now_utc(),
                    scrape_count=1,
                )
                session.add(row)
            else:
                existing.canonical_url = canonical_url
                existing.header = header
                existing.about = about
                existing.connection_count = connection_count
                existing.follower_count = follower_count
                existing.scrape_status = scrape_status
                existing.scrape_warnings = scrape_warnings
                existing.last_scraped_at = now_utc()
                existing.scrape_count = (existing.scrape_count or 0) + 1
                if raw_json is not None:
                    existing.raw_json = raw_json
                existing.updated_at = now_utc()
            session.commit()

    def replace_child_table(
        self,
        vanity: str,
        model_class: type[Base],
        items: list[dict],
        *,
        order_field: str = "order",
    ) -> None:
        """
        Replace the child rows for `vanity` with `items`.
        """
        with self.session_factory() as session:
            session.execute(delete(model_class).where(model_class.vanity == vanity))
            for idx, item in enumerate(items):
                row_data = dict(item)
                order_col = next(
                    (c.name for c in model_class.__table__.columns
                     if c.name.endswith("_order")),
                    None,
                )
                if order_col and order_col in model_class.__table__.c:
                    row_data[order_col] = row_data.get(order_col, idx)
                valid_keys = {c.name for c in model_class.__table__.columns
                              if c.name not in ("id", "scraped_at")}
                row_data = {k: v for k, v in row_data.items() if k in valid_keys}
                row = model_class(vanity=vanity, **row_data)
                session.add(row)
            session.commit()

    def save_raw_response(self, vanity: str, raw_json: dict) -> None:
        with self.session_factory() as session:
            session.add(ProfileRawResponse(vanity=vanity, raw_json=raw_json))
            session.commit()

    # -- Audit --

    def add_audit(
        self,
        *,
        vanity: str,
        field: str,
        endpoint: str,
        query_id: Optional[str],
        response_status: Optional[int],
        parse_outcome: str,
        duration_ms: Optional[int],
        error_detail: Optional[str] = None,
    ) -> None:
        with self.session_factory() as session:
            session.add(ScrapeAudit(
                vanity=vanity,
                field=field,
                endpoint=endpoint,
                query_id=query_id,
                response_status=response_status,
                parse_outcome=parse_outcome,
                duration_ms=duration_ms,
                error_detail=error_detail,
            ))
            session.commit()

    # -- Reads (high-level) --

    def get_profile(self, vanity: str) -> Optional[dict]:
        """Get a profile by vanity. Returns a dict or None."""
        with self.session_factory() as session:
            row = session.get(Profile, vanity)
            if not row:
                return None
            return self._profile_to_dict(session, row)

    def get_stored_profile(self, vanity: str) -> Optional[StoredProfile]:
        """Get a profile as a `StoredProfile` shim object (backwards-compat)."""
        with self.session_factory() as session:
            row = session.get(Profile, vanity)
            if not row:
                return None
            return self._row_to_stored_profile(session, row)

    def list_recent(self, limit: int = 20) -> list[dict]:
        with self.session_factory() as session:
            rows = session.execute(
                select(Profile).order_by(Profile.last_scraped_at.desc()).limit(limit)
            ).scalars().all()
            return [self._profile_to_dict(session, r) for r in rows]

    def list_profiles(self, limit: int = 100) -> list[StoredProfile]:
        """List recent profiles as `StoredProfile` objects (backwards-compat)."""
        with self.session_factory() as session:
            rows = session.execute(
                select(Profile).order_by(Profile.last_scraped_at.desc()).limit(limit)
            ).scalars().all()
            return [self._row_to_stored_profile(session, r) for r in rows]

    def search_profiles(
        self,
        *,
        name: Optional[str] = None,
        company: Optional[str] = None,
        location: Optional[str] = None,
        skill: Optional[str] = None,
        limit: int = 50,
    ) -> list[StoredProfile]:
        """Search profiles by header fields and child-table contents.

        Portable LIKE-based search that works on both SQLite (where
        the JSON column is stored as TEXT) and Postgres (where JSONB
        is also castable to text).
        """
        vanities: Optional[set[str]] = None

        with self.session_factory() as session:
            # name / location: LIKE on the JSON-serialized header
            if name or location:
                stmt = select(Profile)
                conds = []
                if name:
                    needle = f"%{name}%"
                    conds.append(Profile.header.cast(String).ilike(needle))
                if location:
                    needle = f"%{location}%"
                    conds.append(Profile.header.cast(String).ilike(needle))
                if conds:
                    rows = session.execute(stmt.where(and_(*conds))).scalars().all()
                else:
                    rows = session.execute(stmt).scalars().all()
                vanities = {r.vanity for r in rows}
                if not vanities:
                    return []

            # company / skill: LIKE on the child tables
            if company:
                rows = session.execute(
                    select(ProfileExperience.vanity)
                    .where(ProfileExperience.company.ilike(f"%{company}%"))
                ).all()
                hits = {r[0] for r in rows}
                vanities = hits if vanities is None else (vanities & hits)
                if not vanities:
                    return []

            if skill:
                rows = session.execute(
                    select(ProfileSkill.vanity)
                    .where(ProfileSkill.name.ilike(f"%{skill}%"))
                ).all()
                hits = {r[0] for r in rows}
                vanities = hits if vanities is None else (vanities & hits)
                if not vanities:
                    return []

            if vanities is None:
                rows = session.execute(
                    select(Profile).order_by(Profile.last_scraped_at.desc()).limit(limit)
                ).scalars().all()
            else:
                rows = session.execute(
                    select(Profile)
                    .where(Profile.vanity.in_(vanities))
                    .order_by(Profile.last_scraped_at.desc())
                    .limit(limit)
                ).scalars().all()
            return [self._row_to_stored_profile(session, r) for r in rows]

    def delete_profile(self, vanity: str) -> bool:
        """Delete a profile and all its child rows. Returns True if deleted."""
        with self.session_factory() as session:
            row = session.get(Profile, vanity)
            if not row:
                return False
            session.delete(row)
            session.commit()
            return True

    def get_scrape_history(
        self,
        vanity: Optional[str] = None,
        limit: int = 100,
    ) -> list[dict]:
        """
        Return recent `scrape_audit` rows as dicts.

        `vanity` filters to a single profile (or None for all). The dict
        shape matches the old `engine.scraper.storage` `scrape_history` table:
            id, profile_id (= vanity), profile_url, status, error,
            failure_reason, scraped_at
        """
        with self.session_factory() as session:
            stmt = select(ScrapeAudit, Profile.canonical_url).outerjoin(
                Profile, ScrapeAudit.vanity == Profile.vanity,
            ).order_by(ScrapeAudit.scraped_at.desc()).limit(limit)
            if vanity is not None:
                stmt = stmt.where(ScrapeAudit.vanity == vanity)
            rows = session.execute(stmt).all()
            out = []
            for audit, profile_url in rows:
                # Map "parse_outcome" / "error_detail" to old shape's "status"/"error"
                status = "complete" if audit.parse_outcome == "ok" else (
                    "failed" if audit.parse_outcome in ("error", "auth_fail") else "partial"
                )
                out.append({
                    "id": audit.id,
                    "profile_id": audit.vanity,
                    "profile_url": profile_url or "",
                    "status": status,
                    "error": audit.error_detail,
                    "failure_reason": None,
                    "scraped_at": audit.scraped_at.isoformat() if audit.scraped_at else None,
                })
            return out

    def get_stats(self) -> dict:
        """Aggregate counts. Shape matches the old storage's `get_stats()`."""
        with self.session_factory() as session:
            total = session.execute(select(func.count(Profile.vanity))).scalar_one() or 0
            ok = session.execute(
                select(func.count(Profile.vanity)).where(Profile.scrape_status == "ok")
            ).scalar_one() or 0
            complete = session.execute(
                select(func.count(Profile.vanity)).where(Profile.scrape_status == "complete")
            ).scalar_one() or 0
            failed = session.execute(
                select(func.count(Profile.vanity)).where(Profile.scrape_status == "failed")
            ).scalar_one() or 0
            partial = session.execute(
                select(func.count(Profile.vanity)).where(Profile.scrape_status == "partial")
            ).scalar_one() or 0
            # "successful" in the old sense meant scrape_status = 'complete'
            successful = complete + ok
            audit_count = session.execute(select(func.count(ScrapeAudit.id))).scalar_one() or 0
            return {
                "total_profiles": total,
                "successful": successful,
                "failed": failed,
                "partial": partial,
                "total_scrapes": audit_count,
            }

    # -- Internals --

    def _profile_to_dict(self, session: Session, row: Profile) -> dict:
        return {
            "vanity": row.vanity,
            "canonical_url": row.canonical_url,
            "header": row.header,
            "about": row.about,
            "connection_count": row.connection_count,
            "follower_count": row.follower_count,
            "last_scraped_at": row.last_scraped_at.isoformat() if row.last_scraped_at else None,
            "scrape_count": row.scrape_count,
            "scrape_status": row.scrape_status,
            "scrape_warnings": row.scrape_warnings,
            "experience": [self._model_to_dict(e) for e in row.experiences],
            "education": [self._model_to_dict(e) for e in row.educations],
            "skills": [self._model_to_dict(s) for s in row.skills],
            "certifications": [self._model_to_dict(c) for c in row.certifications],
            "projects": [self._model_to_dict(p) for p in row.projects],
            "honors": [self._model_to_dict(h) for h in row.honors],
            "recommendations": [self._model_to_dict(r) for r in row.recommendations],
            "activities": [self._model_to_dict(a) for a in row.activities],
        }

    def _row_to_stored_profile(self, session: Session, row: Profile) -> StoredProfile:
        d = self._profile_to_dict(session, row)
        return StoredProfile(
            vanity=d["vanity"],
            profile_url=d["canonical_url"],
            header=d["header"] or {},
            about=d["about"] or "",
            experience=d["experience"],
            education=d["education"],
            skills=d["skills"],
            certifications=d["certifications"],
            recommendations=d["recommendations"],
            projects=d["projects"],
            honors=d["honors"],
            contact_info={},  # stored in raw_json if needed
            activities=d["activities"],
            scrape_status=d["scrape_status"],
            scrape_warnings=d["scrape_warnings"],
            scrape_duration_ms=0,  # not stored in new schema
            scrape_count=d["scrape_count"],
            last_scraped_at=d["last_scraped_at"] or "",
            updated_at=(row.updated_at.isoformat() if row.updated_at else ""),
            raw_json=row.raw_json,
        )

    @staticmethod
    def _model_to_dict(row: Base) -> dict:
        out: dict = {}
        for col in row.__table__.columns:
            v = getattr(row, col.name, None)
            if isinstance(v, datetime):
                v = v.isoformat()
            out[col.name] = v
        out.pop("id", None)
        out.pop("vanity", None)
        out.pop("scraped_at", None)
        return out

    # -- QueryIdRegistry --

    def make_query_id_registry(self) -> "DBQueryIdRegistry":
        """Build a `DBQueryIdRegistry` backed by this storage's engine."""
        return DBQueryIdRegistry(self.engine)


# ---- DB-backed QueryIdRegistry ----

class DBQueryIdRegistry:
    """
    A `QueryIdRegistry`-compatible interface backed by a SQLAlchemy engine.
    """

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def all(self) -> dict[str, str]:
        with sessionmaker(bind=self.engine, future=True)() as session:
            rows = session.execute(select(QueryIdRegistryRow)).scalars().all()
            return {r.family: r.hash for r in rows}

    def get(self, family: str) -> Optional[str]:
        with sessionmaker(bind=self.engine, future=True)() as session:
            row = session.get(QueryIdRegistryRow, family)
            return row.hash if row else None

    def set(self, family: str, hash_value: str) -> None:
        with sessionmaker(bind=self.engine, future=True)() as session:
            existing = session.get(QueryIdRegistryRow, family)
            if existing:
                existing.hash = hash_value
                existing.last_updated_at = now_utc()
            else:
                session.add(QueryIdRegistryRow(
                    family=family, hash=hash_value, last_updated_at=now_utc(),
                ))
            session.commit()


# Re-export the make_engine helper for convenience
__all__ = [
    "ProfileStorage",
    "StoredProfile",
    "DBQueryIdRegistry",
    "make_storage",
    "make_engine",
]
