"""S2-CRM lead client: interface stub + read-only SQL implementation.

Production calls GET {CRM_BASE_URL}/leads ... ; this ticket ships the stub that
reads the same shapes out of the local database, so the tool contract is fixed
before S2-CRM is delivered. Swap by setting LEAD_LOOKUP_USE_STUBS=false.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ..config import Settings
from ..models import FollowUp, Lead, MeetingNote
from ..types import utcnow


@dataclass
class CrmLeadRow:
    lead_id: uuid.UUID
    company_name: str
    grade: str
    stage: str
    last_contact_at: dt.datetime | None
    next_action: str
    owner_user_id: uuid.UUID
    site_id: uuid.UUID
    contact_name: str = ""
    contact_title: str = ""
    source: str = "inbound"


@dataclass
class CrmLeadPage:
    rows: list[CrmLeadRow] = field(default_factory=list)
    total: int = 0


class CrmClient:
    """Read-only access to the CRM lead objects."""

    def __init__(self, session: Session, settings: Settings, *, team_user_ids: tuple[uuid.UUID, ...] = ()):
        self.session = session
        self.settings = settings
        self.team_user_ids = team_user_ids

    # -- list -------------------------------------------------------------
    def list_leads(
        self,
        *,
        org_id: uuid.UUID,
        site_ids: tuple[uuid.UUID, ...],
        owner_user_ids: tuple[uuid.UUID, ...],
        grade: str | None = None,
        stage: str | None = None,
        no_follow_up_days: int | None = None,
        limit: int = 10,
    ) -> CrmLeadPage:
        now = utcnow()
        stmt = select(Lead).where(
            Lead.org_id == org_id,
            Lead.site_id.in_(site_ids),
            Lead.deleted_at.is_(None),
            Lead.owner_user_id.in_(owner_user_ids),
        )
        if grade:
            stmt = stmt.where(Lead.grade == grade)
        if stage:
            stmt = stmt.where(Lead.stage == stage)
        if no_follow_up_days is not None:
            cutoff = now - dt.timedelta(days=no_follow_up_days)
            stmt = stmt.where(
                (Lead.last_contact_at.is_(None)) | (Lead.last_contact_at < cutoff)
            )

        total = self.session.scalar(
            select(func.count()).select_from(stmt.order_by(None).subquery())
        )
        stmt = stmt.order_by(Lead.last_contact_at.asc().nulls_first(), Lead.id.asc()).limit(limit)
        rows = [self._to_row(lead) for lead in self.session.scalars(stmt).all()]
        return CrmLeadPage(rows=rows, total=int(total or 0))

    # -- detail -----------------------------------------------------------
    def fetch_lead(self, lead_id: uuid.UUID, *, org_id: uuid.UUID) -> CrmLeadRow | None:
        lead = self.session.scalar(
            select(Lead).where(
                Lead.id == lead_id,
                Lead.org_id == org_id,
                Lead.deleted_at.is_(None),
            )
        )
        return self._to_row(lead) if lead else None

    def fetch_follow_ups(self, lead_id: uuid.UUID, limit: int = 3) -> list[FollowUp]:
        return list(
            self.session.scalars(
                select(FollowUp)
                .where(FollowUp.lead_id == lead_id, FollowUp.deleted_at.is_(None))
                .order_by(FollowUp.happened_at.desc(), FollowUp.id.desc())
                .limit(limit)
            ).all()
        )

    def fetch_latest_confirmed_note(self, lead_id: uuid.UUID) -> MeetingNote | None:
        """Confirmed minutes only.

        The filter is in the query, not in the presenter: an unconfirmed draft
        never leaves the data layer, so no formatting bug can leak it.
        """
        return self.session.scalar(
            select(MeetingNote)
            .where(
                MeetingNote.lead_id == lead_id,
                MeetingNote.status == "confirmed",
                MeetingNote.deleted_at.is_(None),
            )
            .order_by(MeetingNote.confirmed_at.desc().nulls_last(), MeetingNote.held_at.desc())
            .limit(1)
        )

    def list_notes(self, lead_id: uuid.UUID, *, include_drafts: bool = False) -> list[MeetingNote]:
        stmt = select(MeetingNote).where(
            MeetingNote.lead_id == lead_id, MeetingNote.deleted_at.is_(None)
        )
        if not include_drafts:
            stmt = stmt.where(MeetingNote.status == "confirmed")
        stmt = stmt.order_by(MeetingNote.held_at.desc())
        return list(self.session.scalars(stmt).all())

    def team_user_ids_for(self, org_id: uuid.UUID, site_ids: tuple[uuid.UUID, ...]) -> tuple[uuid.UUID, ...]:
        """Owners of any non-deleted lead in the caller's sites (S2-IAM scope stub)."""
        rows = self.session.scalars(
            select(Lead.owner_user_id)
            .where(
                Lead.org_id == org_id,
                Lead.site_id.in_(site_ids),
                Lead.deleted_at.is_(None),
            )
            .distinct()
        ).all()
        return tuple(dict.fromkeys(rows))

    @staticmethod
    def _to_row(lead: Lead) -> CrmLeadRow:
        return CrmLeadRow(
            lead_id=lead.id,
            company_name=lead.company_name,
            grade=lead.grade,
            stage=lead.stage,
            last_contact_at=lead.last_contact_at,
            next_action=lead.next_action,
            owner_user_id=lead.owner_user_id,
            site_id=lead.site_id,
            contact_name=lead.contact_name,
            contact_title=lead.contact_title,
            source=lead.source,
        )


def get_crm_client(session: Session, settings: Settings) -> CrmClient:
    return CrmClient(session, settings)
