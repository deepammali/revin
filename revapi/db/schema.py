"""
SQLAlchemy 2.0 schema for the revapi runtime.

Two backends are supported: SQLite (file-based, used in development) and
Postgres (used in production). The same models work for both — the
`JSON` type stores as TEXT in SQLite and JSONB in Postgres.

Tables:
- profiles             : one row per scraped vanity
- profile_experiences  : child of profiles
- profile_educations   : child of profiles
- profile_skills       : child of profiles
- profile_certifications : child of profiles
- profile_projects     : child of profiles
- profile_honors       : child of profiles
- profile_recommendations : child of profiles
- profile_activities   : recent posts, child of profiles
- profile_raw_responses: full ProfileData JSON, child of profiles
- scrape_audit         : per-field API call records
- query_id_registry    : GraphQL family -> hash, mutable at runtime
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    JSON,
    Integer,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
)
from sqlalchemy.orm import DeclarativeBase, relationship


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Profile(Base):
    __tablename__ = "profiles"

    vanity = Column(String, primary_key=True)            # e.g. "williamhgates"
    canonical_url = Column(String, nullable=False)
    header = Column(JSON, nullable=False, default=dict)
    about = Column(Text, nullable=False, default="")
    connection_count = Column(Integer, nullable=True)
    follower_count = Column(Integer, nullable=True)
    last_scraped_at = Column(DateTime(timezone=True), nullable=False, default=now_utc)
    scrape_count = Column(Integer, nullable=False, default=1)
    scrape_status = Column(String, nullable=False, default="ok")
    scrape_warnings = Column(JSON, nullable=False, default=list)
    raw_json = Column(JSON, nullable=True)               # full ProfileData.to_dict()
    created_at = Column(DateTime(timezone=True), nullable=False, default=now_utc)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=now_utc,
                        onupdate=now_utc)

    experiences = relationship("ProfileExperience", back_populates="profile",
                               cascade="all, delete-orphan")
    educations = relationship("ProfileEducation", back_populates="profile",
                              cascade="all, delete-orphan")
    skills = relationship("ProfileSkill", back_populates="profile",
                          cascade="all, delete-orphan")
    certifications = relationship("ProfileCertification", back_populates="profile",
                                  cascade="all, delete-orphan")
    projects = relationship("ProfileProject", back_populates="profile",
                            cascade="all, delete-orphan")
    honors = relationship("ProfileHonor", back_populates="profile",
                          cascade="all, delete-orphan")
    recommendations = relationship("ProfileRecommendation", back_populates="profile",
                                   cascade="all, delete-orphan")
    activities = relationship("ProfileActivity", back_populates="profile",
                              cascade="all, delete-orphan")
    raw_responses = relationship("ProfileRawResponse", back_populates="profile",
                                 cascade="all, delete-orphan")

    __table_args__ = (
        Index("idx_profiles_last_scraped", "last_scraped_at"),
        Index("idx_profiles_status", "scrape_status"),
    )


class ProfileExperience(Base):
    __tablename__ = "profile_experiences"

    id = Column(Integer, primary_key=True, autoincrement=True)
    vanity = Column(String, ForeignKey("profiles.vanity", ondelete="CASCADE"),
                    nullable=False)
    title = Column(String, nullable=False, default="")
    company = Column(String, nullable=False, default="")
    location = Column(String, nullable=True)
    start_date = Column(String, nullable=True)
    end_date = Column(String, nullable=True)
    duration = Column(String, nullable=True)
    description = Column(Text, nullable=True)
    employment_type = Column(String, nullable=True)
    position_order = Column(Integer, nullable=False, default=0)
    scraped_at = Column(DateTime(timezone=True), nullable=False, default=now_utc)

    profile = relationship("Profile", back_populates="experiences")

    __table_args__ = (
        Index("idx_profile_exp_vanity_order", "vanity", "position_order"),
    )


class ProfileEducation(Base):
    __tablename__ = "profile_educations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    vanity = Column(String, ForeignKey("profiles.vanity", ondelete="CASCADE"),
                    nullable=False)
    school = Column(String, nullable=False, default="")
    degree = Column(String, nullable=True)
    field_of_study = Column(String, nullable=True)
    start_date = Column(String, nullable=True)
    end_date = Column(String, nullable=True)
    grade = Column(String, nullable=True)
    activities = Column(Text, nullable=True)
    education_order = Column(Integer, nullable=False, default=0)
    scraped_at = Column(DateTime(timezone=True), nullable=False, default=now_utc)

    profile = relationship("Profile", back_populates="educations")

    __table_args__ = (
        Index("idx_profile_edu_vanity_order", "vanity", "education_order"),
    )


class ProfileSkill(Base):
    __tablename__ = "profile_skills"

    id = Column(Integer, primary_key=True, autoincrement=True)
    vanity = Column(String, ForeignKey("profiles.vanity", ondelete="CASCADE"),
                    nullable=False)
    name = Column(String, nullable=False)
    proficiency = Column(String, nullable=True)
    endorsement_count = Column(Integer, nullable=True)
    skill_order = Column(Integer, nullable=False, default=0)
    scraped_at = Column(DateTime(timezone=True), nullable=False, default=now_utc)

    profile = relationship("Profile", back_populates="skills")

    __table_args__ = (
        UniqueConstraint("vanity", "name", name="uq_profile_skills_vanity_name"),
        Index("idx_profile_skills_vanity", "vanity"),
    )


class ProfileCertification(Base):
    __tablename__ = "profile_certifications"

    id = Column(Integer, primary_key=True, autoincrement=True)
    vanity = Column(String, ForeignKey("profiles.vanity", ondelete="CASCADE"),
                    nullable=False)
    name = Column(String, nullable=False, default="")
    issuer = Column(String, nullable=True)
    issue_date = Column(String, nullable=True)
    expiration_date = Column(String, nullable=True)
    credential_id = Column(String, nullable=True)
    url = Column(String, nullable=True)
    description = Column(Text, nullable=True)
    cert_order = Column(Integer, nullable=False, default=0)
    scraped_at = Column(DateTime(timezone=True), nullable=False, default=now_utc)

    profile = relationship("Profile", back_populates="certifications")

    __table_args__ = (
        Index("idx_profile_cert_vanity_order", "vanity", "cert_order"),
    )


class ProfileProject(Base):
    __tablename__ = "profile_projects"

    id = Column(Integer, primary_key=True, autoincrement=True)
    vanity = Column(String, ForeignKey("profiles.vanity", ondelete="CASCADE"),
                    nullable=False)
    name = Column(String, nullable=False, default="")
    description = Column(Text, nullable=True)
    url = Column(String, nullable=True)
    start_date = Column(String, nullable=True)
    end_date = Column(String, nullable=True)
    members = Column(JSON, nullable=False, default=list)
    project_order = Column(Integer, nullable=False, default=0)
    scraped_at = Column(DateTime(timezone=True), nullable=False, default=now_utc)

    profile = relationship("Profile", back_populates="projects")

    __table_args__ = (
        Index("idx_profile_proj_vanity_order", "vanity", "project_order"),
    )


class ProfileHonor(Base):
    __tablename__ = "profile_honors"

    id = Column(Integer, primary_key=True, autoincrement=True)
    vanity = Column(String, ForeignKey("profiles.vanity", ondelete="CASCADE"),
                    nullable=False)
    title = Column(String, nullable=False, default="")
    issuer = Column(String, nullable=True)
    issue_date = Column(String, nullable=True)
    description = Column(Text, nullable=True)
    honor_order = Column(Integer, nullable=False, default=0)
    scraped_at = Column(DateTime(timezone=True), nullable=False, default=now_utc)

    profile = relationship("Profile", back_populates="honors")

    __table_args__ = (
        Index("idx_profile_honors_vanity_order", "vanity", "honor_order"),
    )


class ProfileRecommendation(Base):
    __tablename__ = "profile_recommendations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    vanity = Column(String, ForeignKey("profiles.vanity", ondelete="CASCADE"),
                    nullable=False)
    recommender_name = Column(String, nullable=True)
    recommender_title = Column(String, nullable=True)
    recommender_company = Column(String, nullable=True)
    text = Column(Text, nullable=True)
    relationship_kind = Column(String, nullable=True)
    rec_order = Column(Integer, nullable=False, default=0)
    scraped_at = Column(DateTime(timezone=True), nullable=False, default=now_utc)

    profile = relationship("Profile", back_populates="recommendations")

    __table_args__ = (
        Index("idx_profile_rec_vanity_order", "vanity", "rec_order"),
    )


class ProfileActivity(Base):
    __tablename__ = "profile_activities"

    id = Column(Integer, primary_key=True, autoincrement=True)
    vanity = Column(String, ForeignKey("profiles.vanity", ondelete="CASCADE"),
                    nullable=False)
    update_urn = Column(String, nullable=False)
    post_text = Column(Text, nullable=True)
    post_url = Column(String, nullable=True)
    posted_at = Column(DateTime(timezone=True), nullable=True)
    reaction_count = Column(Integer, nullable=True)
    comment_count = Column(Integer, nullable=True)
    scraped_at = Column(DateTime(timezone=True), nullable=False, default=now_utc)

    profile = relationship("Profile", back_populates="activities")

    __table_args__ = (
        Index("idx_profile_act_vanity_time", "vanity", "posted_at"),
    )


class ProfileRawResponse(Base):
    __tablename__ = "profile_raw_responses"

    id = Column(Integer, primary_key=True, autoincrement=True)
    vanity = Column(String, ForeignKey("profiles.vanity", ondelete="CASCADE"),
                    nullable=False)
    raw_json = Column(JSON, nullable=False)
    scraped_at = Column(DateTime(timezone=True), nullable=False, default=now_utc)

    profile = relationship("Profile", back_populates="raw_responses")

    __table_args__ = (
        Index("idx_profile_raw_vanity_time", "vanity", "scraped_at"),
    )


class ScrapeAudit(Base):
    __tablename__ = "scrape_audit"

    id = Column(Integer, primary_key=True, autoincrement=True)
    vanity = Column(String, nullable=False, index=True)
    field = Column(String, nullable=False, index=True)
    endpoint = Column(String, nullable=False)
    query_id = Column(String, nullable=True)
    response_status = Column(Integer, nullable=True)
    parse_outcome = Column(String, nullable=False)         # ok | empty | error | auth_fail
    duration_ms = Column(Integer, nullable=True)
    error_detail = Column(Text, nullable=True)
    scraped_at = Column(DateTime(timezone=True), nullable=False, default=now_utc)

    __table_args__ = (
        Index("idx_audit_vanity_time", "vanity", "scraped_at"),
        Index("idx_audit_field_outcome", "field", "parse_outcome"),
    )


class QueryIdRegistryRow(Base):
    __tablename__ = "query_id_registry"

    family = Column(String, primary_key=True)
    hash = Column(String, nullable=False)
    last_updated_at = Column(DateTime(timezone=True), nullable=False, default=now_utc,
                             onupdate=now_utc)


def make_engine(url: str, *, echo: bool = False):
    """
    Create a SQLAlchemy engine. URL examples:
      - sqlite:///data/profiles.db   (file-based, default; relative path)
      - sqlite:////absolute/path.db  (file-based; absolute path)
      - sqlite:///:memory:          (in-memory, for tests)
      - postgresql://user:pass@host:5432/dbname
    """
    if url.startswith("sqlite://"):
        if url == "sqlite:///:memory:":
            # Use StaticPool so the in-memory DB is shared across threads
            # (SingletonThreadPool would only allow the creating thread).
            from sqlalchemy.pool import StaticPool
            return create_engine(
                url, echo=echo, future=True,
                connect_args={"check_same_thread": False},
                poolclass=StaticPool,
            )
        # SQLAlchemy URL semantics:
        #   sqlite:///rel/path.db   -> relative path "rel/path.db"
        #   sqlite:////abs/path.db  -> absolute path "/abs/path.db"
        after_scheme = url[len("sqlite://"):]
        if after_scheme.startswith("//"):
            path = "/" + after_scheme[2:]
        else:
            path = after_scheme.lstrip("/")
        if path and path != ":memory:":
            from pathlib import Path
            p = Path(path)
            if p.parent and str(p.parent) not in (".", "/"):
                p.parent.mkdir(parents=True, exist_ok=True)
        return create_engine(url, echo=echo, future=True)
    if url.startswith("postgres://") or url.startswith("postgresql://"):
        return create_engine(url, echo=echo, future=True, pool_pre_ping=True)
    raise ValueError(f"Unsupported database URL: {url!r}")


def create_all(engine) -> None:
    """Create all tables. Idempotent — safe to call multiple times."""
    Base.metadata.create_all(engine)
