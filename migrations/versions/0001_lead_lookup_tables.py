"""lead_lookup: crm_lead, crm_follow_up, crm_meeting_note, sai_lead_assessment

Revision ID: 0001_lead_lookup
Revises:
Create Date: 2026-11-28

Every business table carries the platform column set: id(UUID), org_id, site_id,
created_at, created_by, updated_at, deleted_at (soft delete).
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_lead_lookup"
down_revision = None
branch_labels = None
depends_on = None

COMMON = [
    sa.Column("id", sa.Uuid(), primary_key=True),
    sa.Column("org_id", sa.Uuid(), nullable=False),
    sa.Column("site_id", sa.Uuid(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("created_by", sa.Uuid(), nullable=True),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
]


def upgrade() -> None:
    op.create_table(
        "crm_lead",
        *COMMON,
        sa.Column("company_name", sa.String(120), nullable=False),
        sa.Column("grade", sa.String(1), nullable=False, server_default="C"),
        sa.Column("stage", sa.String(32), nullable=False, server_default="new"),
        sa.Column("owner_user_id", sa.Uuid(), nullable=False),
        sa.Column("next_action", sa.String(200), nullable=False, server_default=""),
        sa.Column("last_contact_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("contact_name", sa.String(60), nullable=False, server_default=""),
        sa.Column("contact_title", sa.String(60), nullable=False, server_default=""),
        sa.Column("source", sa.String(40), nullable=False, server_default="inbound"),
    )
    op.create_index("ix_lead_org_site", "crm_lead", ["org_id", "site_id"])
    op.create_index("ix_lead_owner", "crm_lead", ["owner_user_id"])

    op.create_table(
        "crm_follow_up",
        *COMMON,
        sa.Column("lead_id", sa.Uuid(), sa.ForeignKey("crm_lead.id"), nullable=False),
        sa.Column("happened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("channel", sa.String(24), nullable=False, server_default="visit"),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("next_step", sa.String(200), nullable=False, server_default=""),
    )
    op.create_index("ix_follow_up_lead_time", "crm_follow_up", ["lead_id", "happened_at"])

    op.create_table(
        "crm_meeting_note",
        *COMMON,
        sa.Column("lead_id", sa.Uuid(), sa.ForeignKey("crm_lead.id"), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("held_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("needs", sa.Text(), nullable=False, server_default=""),
        sa.Column("next_step", sa.String(200), nullable=False, server_default=""),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confirmed_by", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "status in ('draft','pending_review','confirmed','rejected')",
            name="ck_note_status",
        ),
    )
    op.create_index("ix_note_lead_status", "crm_meeting_note", ["lead_id", "status"])

    op.create_table(
        "sai_lead_assessment",
        *COMMON,
        sa.Column("lead_id", sa.Uuid(), sa.ForeignKey("crm_lead.id"), nullable=False),
        sa.Column("suggested_grade", sa.String(1), nullable=False, server_default="C"),
        sa.Column("score", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rationale", sa.Text(), nullable=False, server_default=""),
        sa.Column("model_version", sa.String(40), nullable=False, server_default="stub-1"),
    )


def downgrade() -> None:
    op.drop_table("sai_lead_assessment")
    op.drop_index("ix_note_lead_status", table_name="crm_meeting_note")
    op.drop_table("crm_meeting_note")
    op.drop_index("ix_follow_up_lead_time", table_name="crm_follow_up")
    op.drop_table("crm_follow_up")
    op.drop_index("ix_lead_owner", table_name="crm_lead")
    op.drop_index("ix_lead_org_site", table_name="crm_lead")
    op.drop_table("crm_lead")
