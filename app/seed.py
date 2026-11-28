"""Fictional demo data. No real person, company or contact detail is used.

Run `python -m app.seed` to (re)create a local dev database with five leads,
follow-ups, confirmed and draft minutes.
"""

from __future__ import annotations

import datetime as dt
import uuid

from sqlalchemy.orm import Session

from .config import Settings
from .db import configure, session_scope
from .models import AiAssessment, FollowUp, Lead, MeetingNote
from .types import utcnow

ORG_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")
SITE_A = uuid.UUID("22222222-2222-4222-8222-222222222222")
SITE_B = uuid.UUID("33333333-3333-4333-8333-333333333333")

# The two salespeople and one manager used by every example and test.
SALES_1 = uuid.UUID("aaaaaaaa-0000-4000-8000-000000000001")
SALES_2 = uuid.UUID("aaaaaaaa-0000-4000-8000-000000000002")
MANAGER = uuid.UUID("bbbbbbbb-0000-4000-8000-000000000009")

LEAD_NOVA = uuid.UUID("c0000000-0000-4000-8000-000000000001")
LEAD_ORBIT = uuid.UUID("c0000000-0000-4000-8000-000000000002")
LEAD_PINE = uuid.UUID("c0000000-0000-4000-8000-000000000003")
LEAD_LANTERN = uuid.UUID("c0000000-0000-4000-8000-000000000004")
LEAD_HARBOR = uuid.UUID("c0000000-0000-4000-8000-000000000005")


def _days_ago(days: int) -> dt.datetime:
    return utcnow() - dt.timedelta(days=days)


def seed(session: Session) -> dict:
    """Insert the fictional dataset. Returns the ids for assertions."""
    leads = [
        Lead(
            id=LEAD_NOVA,
            org_id=ORG_ID,
            site_id=SITE_A,
            company_name="示例科技有限公司",
            grade="A",
            stage="qualified",
            owner_user_id=SALES_1,
            next_action="发出联合方案初稿",
            last_contact_at=_days_ago(12),
            contact_name="张明远",
            contact_title="行政总监",
            source="referral",
            created_by=SALES_1,
        ),
        Lead(
            id=LEAD_ORBIT,
            org_id=ORG_ID,
            site_id=SITE_A,
            company_name="环轨数据服务",
            grade="B",
            stage="visit_done",
            owner_user_id=SALES_1,
            next_action="等对方确认预算口径",
            last_contact_at=_days_ago(3),
            contact_name="李宛",
            contact_title="采购经理",
            source="event",
            created_by=SALES_1,
        ),
        Lead(
            id=LEAD_PINE,
            org_id=ORG_ID,
            site_id=SITE_A,
            company_name="松间文化传播",
            grade="A",
            stage="proposal",
            owner_user_id=SALES_2,
            next_action="补一版活动场地报价",
            last_contact_at=_days_ago(20),
            contact_name="周齐",
            contact_title="创始人",
            source="inbound",
            created_by=SALES_2,
        ),
        Lead(
            id=LEAD_LANTERN,
            org_id=ORG_ID,
            site_id=SITE_A,
            company_name="灯野智能装备",
            grade="C",
            stage="contacted",
            owner_user_id=SALES_2,
            next_action="约下周现场踏勘",
            last_contact_at=None,
            contact_name="孙可",
            contact_title="运营负责人",
            source="outbound",
            created_by=SALES_2,
        ),
        Lead(
            id=LEAD_HARBOR,
            org_id=ORG_ID,
            site_id=SITE_A,
            company_name="港屿物流",
            grade="D",
            stage="new",
            owner_user_id=SALES_1,
            next_action="先做一轮背景了解",
            last_contact_at=_days_ago(100),
            contact_name="吴岚",
            contact_title="行政主管",
            source="inbound",
            created_by=SALES_1,
        ),
    ]
    session.add_all(leads)

    session.add_all(
        [
            FollowUp(
                org_id=ORG_ID,
                site_id=SITE_A,
                lead_id=LEAD_NOVA,
                happened_at=_days_ago(12),
                channel="visit",
                summary="对方介绍了三个部门的会议需求，强调周五下午场地紧张，希望有固定档期。",
                next_step="出联合方案，标注可预留档期",
                created_by=SALES_1,
            ),
            FollowUp(
                org_id=ORG_ID,
                site_id=SITE_A,
                lead_id=LEAD_NOVA,
                happened_at=_days_ago(26),
                channel="call",
                summary="初次电话，确认对方今年新增两个办公点，会员权益是主要关注点。",
                next_step="约现场拜访",
                created_by=SALES_1,
            ),
            FollowUp(
                org_id=ORG_ID,
                site_id=SITE_A,
                lead_id=LEAD_NOVA,
                happened_at=_days_ago(40),
                channel="event",
                summary="在行业沙龙上交换名片，对方对产业对接活动感兴趣。",
                next_step="发送场地手册",
                created_by=SALES_1,
            ),
            FollowUp(
                org_id=ORG_ID,
                site_id=SITE_A,
                lead_id=LEAD_NOVA,
                happened_at=_days_ago(60),
                channel="email",
                summary="第一封介绍邮件，未回复。",
                next_step="换电话联系",
                created_by=SALES_1,
            ),
            FollowUp(
                org_id=ORG_ID,
                site_id=SITE_A,
                lead_id=LEAD_PINE,
                happened_at=_days_ago(20),
                channel="visit",
                summary="对方希望把年度发布会放在我们场地，需要舞台与直播支持。",
                next_step="给出含直播的报价",
                created_by=SALES_2,
            ),
        ]
    )

    session.add_all(
        [
            MeetingNote(
                org_id=ORG_ID,
                site_id=SITE_A,
                lead_id=LEAD_NOVA,
                status="confirmed",
                held_at=_days_ago(12),
                needs="需要可容纳 40 人的固定会议室档期，以及产业对接活动的参与名额。",
                next_step="联合方案里写清档期与名额",
                confirmed_at=_days_ago(11),
                confirmed_by=MANAGER,
                created_by=MANAGER,
            ),
            MeetingNote(
                org_id=ORG_ID,
                site_id=SITE_A,
                lead_id=LEAD_NOVA,
                status="draft",
                held_at=_days_ago(1),
                needs="【AI 草稿·未复核】对方提到明年可能扩到三个办公点，预算翻倍。",
                next_step="【AI 草稿·未复核】下周发续约意向书",
                created_by=SALES_1,
            ),
            MeetingNote(
                org_id=ORG_ID,
                site_id=SITE_A,
                lead_id=LEAD_ORBIT,
                status="draft",
                held_at=_days_ago(2),
                needs="【AI 草稿·未复核】需要独立工位 20 个。",
                next_step="【AI 草稿·未复核】报价单待复核",
                created_by=SALES_1,
            ),
        ]
    )

    session.add_all(
        [
            AiAssessment(
                org_id=ORG_ID,
                site_id=SITE_A,
                lead_id=LEAD_NOVA,
                suggested_grade="A",
                score=86,
                rationale="需求明确、有预算窗口、决策链短，历史互动频次高。",
                model_version="stub-ai-1",
                created_by=MANAGER,
            ),
            AiAssessment(
                org_id=ORG_ID,
                site_id=SITE_A,
                lead_id=LEAD_PINE,
                suggested_grade="A",
                score=79,
                rationale="有明确活动时间点，但预算尚未确认。",
                model_version="stub-ai-1",
                created_by=MANAGER,
            ),
        ]
    )
    session.commit()
    return {
        "org_id": ORG_ID,
        "sites": {"a": SITE_A, "b": SITE_B},
        "users": {"sales1": SALES_1, "sales2": SALES_2, "manager": MANAGER},
        "leads": {
            "nova": LEAD_NOVA,
            "orbit": LEAD_ORBIT,
            "pine": LEAD_PINE,
            "lantern": LEAD_LANTERN,
            "harbor": LEAD_HARBOR,
        },
    }


def main() -> None:
    settings = Settings.from_env()
    configure(settings)
    from .db import create_all

    create_all()
    with session_scope() as session:
        ids = seed(session)
    print("seeded org", ids["org_id"], "leads", len(ids["leads"]))


if __name__ == "__main__":
    main()
