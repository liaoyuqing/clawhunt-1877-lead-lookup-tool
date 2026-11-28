"""SQLAlchemy 2 mapped models.

Every business table carries the platform-wide column set: id(UUID), org_id,
site_id, created_at, created_by, updated_at, deleted_at (soft delete). Rows are
never physically removed by application code.
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Optional

from sqlalchemy import ForeignKey, Index, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base
from .types import UTCDateTime, utcnow


class Lead(Base):
    __tablename__ = "crm_lead"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    company_name: Mapped[str] = mapped_column(String(120), nullable=False)
    grade: Mapped[str] = mapped_column(String(1), nullable=False, default="C")
    stage: Mapped[str] = mapped_column(String(32), nullable=False, default="new")
    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    next_action: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    last_contact_at: Mapped[Optional[dt.datetime]] = mapped_column(UTCDateTime(), nullable=True)
    # Contact details are PII: callers must mark them x-pii and mask them.
    contact_name: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    contact_title: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    source: Mapped[str] = mapped_column(String(40), nullable=False, default="inbound")
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    updated_at: Mapped[dt.datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )
    deleted_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime(), nullable=True)

    follow_ups: Mapped[list["FollowUp"]] = relationship(back_populates="lead")
    notes: Mapped[list["MeetingNote"]] = relationship(back_populates="lead")

    __table_args__ = (
        Index("ix_lead_org_site", "org_id", "site_id"),
        Index("ix_lead_owner", "owner_user_id"),
    )


class FollowUp(Base):
    __tablename__ = "crm_follow_up"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    lead_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("crm_lead.id"), nullable=False)
    happened_at: Mapped[dt.datetime] = mapped_column(UTCDateTime(), nullable=False, default=utcnow)
    channel: Mapped[str] = mapped_column(String(24), nullable=False, default="visit")
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    next_step: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    updated_at: Mapped[dt.datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )
    deleted_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime(), nullable=True)

    lead: Mapped[Lead] = relationship(back_populates="follow_ups")

    __table_args__ = (Index("ix_follow_up_lead_time", "lead_id", "happened_at"),)


class MeetingNote(Base):
    """AI meeting minutes.

    Only rows with status="confirmed" may ever be surfaced to the assistant.
    Drafts are stored (the recorder needs them) but stay invisible to the tool.
    """

    __tablename__ = "crm_meeting_note"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    lead_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("crm_lead.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    held_at: Mapped[dt.datetime] = mapped_column(UTCDateTime(), nullable=False, default=utcnow)
    needs: Mapped[str] = mapped_column(Text, nullable=False, default="")
    next_step: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    confirmed_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    confirmed_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    updated_at: Mapped[dt.datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )
    deleted_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime(), nullable=True)

    lead: Mapped[Lead] = relationship(back_populates="notes")

    __table_args__ = (Index("ix_note_lead_status", "lead_id", "status"),)


class AiAssessment(Base):
    """S2-CRM / S5-SAI initial AI judgement (初判) snapshot."""

    __tablename__ = "sai_lead_assessment"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    lead_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("crm_lead.id"), nullable=False)
    suggested_grade: Mapped[str] = mapped_column(String(1), nullable=False, default="C")
    score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rationale: Mapped[str] = mapped_column(Text, nullable=False, default="")
    model_version: Mapped[str] = mapped_column(String(40), nullable=False, default="stub-1")
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    updated_at: Mapped[dt.datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )
    deleted_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime(), nullable=True)
