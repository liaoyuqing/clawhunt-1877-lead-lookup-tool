"""lead_lookup: the read-only tool registered for the employee assistant.

Two modes:

* list   - "which A-grade leads of mine have not been touched this week"
* detail - "what did we talk about at the last visit to 示例科技"

Every read is scoped to the caller's identity. A salesperson asking for
owner=team is refused (permission_denied) instead of being silently downgraded
to their own rows, because a silent downgrade looks like "the team has no
leads" to the model and produces a false answer.
"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from ..clients.crm import CrmClient
from ..clients.sai import SaiClient
from ..config import Settings
from ..errors import InvalidArgument, NotFound, PermissionDenied
from ..iam import Identity
from ..presenter import BUDGET_DEFAULT, detail_payload, fit_budget, lead_row
from ..types import utcnow
from .registry import TOOL_REGISTRY, ToolSpec, register
from .schema_lead_lookup import LeadLookupParams, parameters_schema

TOOL_NAME = "lead_lookup"
TOOL_DESCRIPTION = (
    "只读查询「我负责的线索 / 跟进记录 / 已确认纪要」。"
    "mode=list 列线索（可按分档、阶段、超期未跟进筛选）；"
    "mode=detail 用 lead_id 取单条线索的基本信息、最近 3 次跟进与最新已确认纪要。"
    "不返回任何未经复核确认的 AI 草稿。"
)


class LeadLookupService:
    def __init__(
        self,
        session: Session,
        settings: Settings,
        identity: Identity,
        *,
        crm: CrmClient | None = None,
        sai: SaiClient | None = None,
    ):
        self.session = session
        self.settings = settings
        self.identity = identity
        self.crm = crm or CrmClient(session, settings)
        self.sai = sai or SaiClient(session, settings)

    # -- scope ------------------------------------------------------------
    def _scope(self, params: LeadLookupParams) -> tuple[tuple[uuid.UUID, ...], tuple[uuid.UUID, ...]]:
        """Resolve (site_ids, owner_user_ids) or raise PermissionDenied."""
        identity = self.identity
        if params.owner == "team":
            if not identity.is_manager:
                raise PermissionDenied(
                    "owner=team 仅主管可用；业务员只能查询本人负责的线索",
                    field="owner",
                    details={
                        "role": identity.role,
                        "allowed_owners": ["me"],
                        "hint": "改用 owner=me 查询本人线索，或联系主管代为查看团队数据",
                    },
                )
            site_ids = tuple(identity.managed_site_ids) or (identity.site_id,)
            owners = self.crm.team_user_ids_for(identity.org_id, site_ids)
            if not owners:
                owners = (identity.user_id,)
            return site_ids, owners
        return (identity.site_id,), (identity.user_id,)

    # -- entry points -----------------------------------------------------
    def run(self, params: LeadLookupParams) -> dict:
        if params.is_detail:
            return self.detail(params)
        return self.list(params)

    def list(self, params: LeadLookupParams) -> dict:
        site_ids, owner_ids = self._scope(params)
        page = self.crm.list_leads(
            org_id=self.identity.org_id,
            site_ids=site_ids,
            owner_user_ids=owner_ids,
            grade=params.grade,
            stage=params.stage,
            no_follow_up_days=params.no_follow_up_days,
            limit=params.limit,
        )
        payload = {
            "mode": "list",
            "owner": params.owner,
            "filters": {
                "grade": params.grade,
                "stage": params.stage,
                "no_follow_up_days": params.no_follow_up_days,
            },
            "total_matched": page.total,
            "returned": len(page.rows),
            "truncated": page.total > len(page.rows),
            "leads": [lead_row(row) for row in page.rows],
        }
        if not page.rows:
            payload["empty_reason"] = "没有符合条件的线索（若非预期，可放宽 grade / stage / no_follow_up_days）"
        return fit_budget(payload, self.settings.result_char_budget or BUDGET_DEFAULT)

    def detail(self, params: LeadLookupParams) -> dict:
        assert params.lead_id is not None
        lead = self.crm.fetch_lead(params.lead_id, org_id=self.identity.org_id)
        if lead is None:
            raise NotFound("线索不存在或已删除", field="lead_id")
        if not self.identity.can_see_site(lead.site_id):
            raise PermissionDenied("该线索不在你的数据范围内", field="lead_id")
        if lead.owner_user_id != self.identity.user_id and not self.identity.is_manager:
            raise PermissionDenied(
                "该线索不由你负责，业务员只能查看本人线索的详情", field="lead_id"
            )
        follow_ups = self.crm.fetch_follow_ups(params.lead_id, limit=3)
        note = self.crm.fetch_latest_confirmed_note(params.lead_id)
        assessment = self.sai.fetch_assessment(params.lead_id)
        return detail_payload(
            lead=lead,
            follow_ups=follow_ups,
            note=note,
            assessment=assessment,
            budget=self.settings.result_char_budget or BUDGET_DEFAULT,
        )


def build_handler(session_factory, settings, identity: Identity):
    """Return a callable matching the tool contract for the given identity."""

    def handler(**kwargs) -> dict:
        params = LeadLookupParams.model_validate(kwargs)
        session = session_factory()
        try:
            service = LeadLookupService(session, settings, identity)
            result = service.run(params)
            session.commit()
            return result
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    return handler


def register_lead_lookup(char_budget: int = BUDGET_DEFAULT) -> ToolSpec:
    """Register the tool schema. Handlers are bound per request identity."""
    existing = TOOL_REGISTRY.get(TOOL_NAME)
    if existing is not None:
        return existing
    spec = ToolSpec(
        name=TOOL_NAME,
        description=TOOL_DESCRIPTION,
        parameters=parameters_schema(),
        handler=tool_binding,  # the runtime binds identity/session per call
        char_budget=char_budget,
        read_only=True,
        tags=("crm", "read-only", "assistant"),
    )
    return register(spec)


def tool_binding(session, settings, identity, payload: dict) -> dict:
    """Execute one call coming from the assistant runtime."""
    params = LeadLookupParams.model_validate(payload)
    service = LeadLookupService(session, settings, identity)
    return service.run(params)
