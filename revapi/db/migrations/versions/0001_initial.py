"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-08-29

Creates all 14 tables defined in revapi/db/schema.py.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "profiles",
        sa.Column("vanity", sa.String(), primary_key=True),
        sa.Column("canonical_url", sa.String(), nullable=False),
        sa.Column("header", sa.JSON(), nullable=False),
        sa.Column("about", sa.Text(), nullable=False, server_default=""),
        sa.Column("connection_count", sa.Integer(), nullable=True),
        sa.Column("follower_count", sa.Integer(), nullable=True),
        sa.Column("last_scraped_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("scrape_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("scrape_status", sa.String(), nullable=False, server_default="ok"),
        sa.Column("scrape_warnings", sa.JSON(), nullable=False),
        sa.Column("raw_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("idx_profiles_last_scraped", "profiles", ["last_scraped_at"])
    op.create_index("idx_profiles_status", "profiles", ["scrape_status"])

    op.create_table(
        "profile_experiences",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("vanity", sa.String(), sa.ForeignKey("profiles.vanity", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(), nullable=False, server_default=""),
        sa.Column("company", sa.String(), nullable=False, server_default=""),
        sa.Column("location", sa.String(), nullable=True),
        sa.Column("start_date", sa.String(), nullable=True),
        sa.Column("end_date", sa.String(), nullable=True),
        sa.Column("duration", sa.String(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("employment_type", sa.String(), nullable=True),
        sa.Column("position_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("scraped_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("idx_profile_exp_vanity_order", "profile_experiences", ["vanity", "position_order"])

    op.create_table(
        "profile_educations",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("vanity", sa.String(), sa.ForeignKey("profiles.vanity", ondelete="CASCADE"), nullable=False),
        sa.Column("school", sa.String(), nullable=False, server_default=""),
        sa.Column("degree", sa.String(), nullable=True),
        sa.Column("field_of_study", sa.String(), nullable=True),
        sa.Column("start_date", sa.String(), nullable=True),
        sa.Column("end_date", sa.String(), nullable=True),
        sa.Column("grade", sa.String(), nullable=True),
        sa.Column("activities", sa.Text(), nullable=True),
        sa.Column("education_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("scraped_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("idx_profile_edu_vanity_order", "profile_educations", ["vanity", "education_order"])

    op.create_table(
        "profile_skills",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("vanity", sa.String(), sa.ForeignKey("profiles.vanity", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("proficiency", sa.String(), nullable=True),
        sa.Column("endorsement_count", sa.Integer(), nullable=True),
        sa.Column("skill_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("scraped_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("vanity", "name", name="uq_profile_skills_vanity_name"),
    )
    op.create_index("idx_profile_skills_vanity", "profile_skills", ["vanity"])

    op.create_table(
        "profile_certifications",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("vanity", sa.String(), sa.ForeignKey("profiles.vanity", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(), nullable=False, server_default=""),
        sa.Column("issuer", sa.String(), nullable=True),
        sa.Column("issue_date", sa.String(), nullable=True),
        sa.Column("expiration_date", sa.String(), nullable=True),
        sa.Column("credential_id", sa.String(), nullable=True),
        sa.Column("url", sa.String(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("cert_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("scraped_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("idx_profile_cert_vanity_order", "profile_certifications", ["vanity", "cert_order"])

    op.create_table(
        "profile_projects",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("vanity", sa.String(), sa.ForeignKey("profiles.vanity", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(), nullable=False, server_default=""),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("url", sa.String(), nullable=True),
        sa.Column("start_date", sa.String(), nullable=True),
        sa.Column("end_date", sa.String(), nullable=True),
        sa.Column("members", sa.JSON(), nullable=False),
        sa.Column("project_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("scraped_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("idx_profile_proj_vanity_order", "profile_projects", ["vanity", "project_order"])

    op.create_table(
        "profile_honors",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("vanity", sa.String(), sa.ForeignKey("profiles.vanity", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(), nullable=False, server_default=""),
        sa.Column("issuer", sa.String(), nullable=True),
        sa.Column("issue_date", sa.String(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("honor_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("scraped_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("idx_profile_honors_vanity_order", "profile_honors", ["vanity", "honor_order"])

    op.create_table(
        "profile_recommendations",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("vanity", sa.String(), sa.ForeignKey("profiles.vanity", ondelete="CASCADE"), nullable=False),
        sa.Column("recommender_name", sa.String(), nullable=True),
        sa.Column("recommender_title", sa.String(), nullable=True),
        sa.Column("recommender_company", sa.String(), nullable=True),
        sa.Column("text", sa.Text(), nullable=True),
        sa.Column("relationship_kind", sa.String(), nullable=True),
        sa.Column("rec_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("scraped_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("idx_profile_rec_vanity_order", "profile_recommendations", ["vanity", "rec_order"])

    op.create_table(
        "profile_activities",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("vanity", sa.String(), sa.ForeignKey("profiles.vanity", ondelete="CASCADE"), nullable=False),
        sa.Column("update_urn", sa.String(), nullable=False),
        sa.Column("post_text", sa.Text(), nullable=True),
        sa.Column("post_url", sa.String(), nullable=True),
        sa.Column("posted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reaction_count", sa.Integer(), nullable=True),
        sa.Column("comment_count", sa.Integer(), nullable=True),
        sa.Column("scraped_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("idx_profile_act_vanity_time", "profile_activities", ["vanity", "posted_at"])

    op.create_table(
        "profile_raw_responses",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("vanity", sa.String(), sa.ForeignKey("profiles.vanity", ondelete="CASCADE"), nullable=False),
        sa.Column("raw_json", sa.JSON(), nullable=False),
        sa.Column("scraped_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("idx_profile_raw_vanity_time", "profile_raw_responses", ["vanity", "scraped_at"])

    op.create_table(
        "scrape_audit",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("vanity", sa.String(), nullable=False),
        sa.Column("field", sa.String(), nullable=False),
        sa.Column("endpoint", sa.String(), nullable=False),
        sa.Column("query_id", sa.String(), nullable=True),
        sa.Column("response_status", sa.Integer(), nullable=True),
        sa.Column("parse_outcome", sa.String(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.Column("scraped_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("idx_audit_vanity_time", "scrape_audit", ["vanity", "scraped_at"])
    op.create_index("idx_audit_field_outcome", "scrape_audit", ["field", "parse_outcome"])

    op.create_table(
        "query_id_registry",
        sa.Column("family", sa.String(), primary_key=True),
        sa.Column("hash", sa.String(), nullable=False),
        sa.Column("last_updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("query_id_registry")
    op.drop_table("scrape_audit")
    op.drop_table("profile_raw_responses")
    op.drop_table("profile_activities")
    op.drop_table("profile_recommendations")
    op.drop_table("profile_honors")
    op.drop_table("profile_projects")
    op.drop_table("profile_certifications")
    op.drop_table("profile_skills")
    op.drop_table("profile_educations")
    op.drop_table("profile_experiences")
    op.drop_table("profiles")
