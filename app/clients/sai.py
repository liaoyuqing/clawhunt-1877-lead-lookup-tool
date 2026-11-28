"""S5-SAI 招商 AI client: initial assessment (初判) and minutes extraction.

Production calls GET {SAI_BASE_URL}/leads/{id}/assessment and
GET {SAI_BASE_URL}/minutes/{id}. The stub reads the AI assessment snapshot table
and re-derives a rationale deterministically; it never fabricates an assessment
that was not produced by the (stubbed) model service.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import AiAssessment


@dataclass
class LeadAssessment:
    lead_id: uuid.UUID
    suggested_grade: str
    score: int
    rationale: str
    model_version: str


class SaiClient:
    def __init__(self, session: Session, settings: Settings):
        self.session = session
        self.settings = settings

    def fetch_assessment(self, lead_id: uuid.UUID) -> LeadAssessment | None:
        row = self.session.scalar(
            select(AiAssessment)
            .where(AiAssessment.lead_id == lead_id, AiAssessment.deleted_at.is_(None))
            .order_by(AiAssessment.created_at.desc())
            .limit(1)
        )
        if row is None:
            return None
        return LeadAssessment(
            lead_id=row.lead_id,
            suggested_grade=row.suggested_grade,
            score=row.score,
            rationale=row.rationale,
            model_version=row.model_version,
        )


def get_sai_client(session: Session, settings: Settings) -> SaiClient:
    return SaiClient(session, settings)
