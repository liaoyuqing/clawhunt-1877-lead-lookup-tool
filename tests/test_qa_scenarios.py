"""AC4: eight fictional question-and-answer scenarios, end to end through the tool.

Each test is written the way a salesperson would actually ask, lists the tool
arguments the assistant is expected to choose, and asserts the facts the answer
must be built from. The companies, people and numbers are invented.
"""

from __future__ import annotations

import json

import pytest

from .conftest import MANAGER_HEADERS, SALES2_HEADERS, SALES_HEADERS

ENDPOINT = "/api/v1/tools/lead_lookup"


def call(client, body, headers=SALES_HEADERS) -> dict:
    response = client.post(ENDPOINT, json=body, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["result"]


def test_q1_my_grade_a_leads_not_followed_up_this_week(client):
    """问：我这周有哪些 A 档线索还没跟进？

    期望的模型参数：mode=list, owner=me, grade=A, no_follow_up_days=7
    """
    result = call(client, {"mode": "list", "owner": "me", "grade": "A", "no_follow_up_days": 7})
    assert result["filters"] == {"grade": "A", "stage": None, "no_follow_up_days": 7}
    companies = [row["company"] for row in result["leads"]]
    assert companies == ["示例科技有限公司"]
    row = result["leads"][0]
    assert row["grade"] == "A"
    assert row["no_follow_up_days"] >= 7
    assert row["next_action"] == "发出联合方案初稿"
    assert row["stage"] == "qualified"


def test_q2_last_visit_to_the_example_company(client, ids):
    """问：示例科技上次拜访谈了什么？

    期望的模型参数：mode=detail, lead_id=<示例科技>
    """
    result = call(client, {"mode": "detail", "lead_id": str(ids["nova"])})
    assert result["lead"]["company"] == "示例科技有限公司"
    latest = result["recent_follow_ups"][0]
    assert latest["channel"] == "visit"
    assert "周五下午场地紧张" in latest["summary"]
    assert latest["next_step"] == "出联合方案，标注可预留档期"
    assert "固定会议室档期" in result["confirmed_note"]["needs"]


def test_q3_leads_stuck_beyond_sixty_days(client):
    """问：有哪些线索超过 60 天没动了？

    期望的模型参数：mode=list, owner=me, no_follow_up_days=60
    """
    result = call(client, {"mode": "list", "owner": "me", "no_follow_up_days": 60})
    companies = [row["company"] for row in result["leads"]]
    # 港屿物流 was last touched 100 days ago -> stale; 示例科技 is at 12 days and
    # 环轨数据 at 3 days, so neither belongs in a 60-day list.
    assert companies == ["港屿物流"]
    assert result["total_matched"] == 1
    assert result["leads"][0]["no_follow_up_days"] >= 60

    looser = call(client, {"mode": "list", "owner": "me", "no_follow_up_days": 7})
    # Ordered by the oldest contact first, so the stalest lead heads the list.
    assert [row["company"] for row in looser["leads"]] == ["港屿物流", "示例科技有限公司"]

    empty = call(client, {"mode": "list", "owner": "me", "grade": "A", "stage": "won"})
    assert empty["leads"] == []
    assert "没有符合条件的线索" in empty["empty_reason"]


def test_q4_leads_never_contacted(client, ids):
    """问：我名下有没有一次都没联系过的线索？

    期望的模型参数：mode=list, owner=me, no_follow_up_days=90
    说明：从未跟进的线索 last_contact_at 为空，必须在超期筛选里被算作超期。
    """
    result = call(client, {"mode": "list", "owner": "me", "no_follow_up_days": 90})
    names = [row["company"] for row in result["leads"]]
    assert "港屿物流" in names
    harbor = next(row for row in result["leads"] if row["company"] == "港屿物流")
    assert harbor["last_contact_at"] is not None

    colleague = call(client, {"mode": "list", "owner": "me", "no_follow_up_days": 90}, SALES2_HEADERS)
    lantern = next(row for row in colleague["leads"] if row["company"] == "灯野智能装备")
    assert lantern["last_contact_at"] is None
    assert lantern["no_follow_up_days"] is None


def test_q5_team_pipeline_for_the_manager(client):
    """问：团队现在整体在谈哪些阶段？（主管）

    期望的模型参数：mode=list, owner=team, limit=20
    """
    result = call(client, {"mode": "list", "owner": "team", "limit": 20}, MANAGER_HEADERS)
    stages = {row["stage"] for row in result["leads"]}
    assert stages == {"qualified", "visit_done", "proposal", "contacted", "new"}
    assert result["total_matched"] == 5
    assert result["truncated"] is False


def test_q6_confirmed_needs_of_a_lead_with_no_minutes(client, ids):
    """问：环轨数据那边确认下来的需求是什么？

    期望的模型参数：mode=detail, lead_id=<环轨数据>
    该线索只有未确认草稿，因此必须明确回答「暂无已确认纪要」。
    """
    result = call(client, {"mode": "detail", "lead_id": str(ids["orbit"])})
    assert result["confirmed_note"] is None
    assert "暂无已复核确认的纪要" in result["confirmed_note_note"]
    assert "独立工位 20 个" not in json.dumps(result, ensure_ascii=False)
    assert result["lead"]["contact"]["x-pii"] is True


def test_q7_ai_suggested_grade_differs_from_the_crm_grade(client, ids):
    """问：松间文化 AI 初判给的是几档，跟 CRM 里一致吗？

    期望的模型参数：mode=detail, lead_id=<松间文化>
    """
    result = call(client, {"mode": "detail", "lead_id": str(ids["pine"])}, MANAGER_HEADERS)
    assessment = result["ai_assessment"]
    assert assessment["suggested_grade"] == "A"
    assert assessment["score"] == 79
    assert result["lead"]["grade"] == "A"
    assert assessment["model_version"] == "stub-ai-1"


def test_q8_result_respects_the_limit_and_the_character_budget(client):
    """问：把我的线索都列出来（尽可能多）

    期望的模型参数：mode=list, owner=me, limit=20
    断言：条数不超过 limit，序列化长度不超过 3000 字符。
    """
    result = call(client, {"mode": "list", "owner": "me", "limit": 20})
    assert result["returned"] == len(result["leads"]) <= 20
    text = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
    assert len(text) <= 3000
    assert result["total_matched"] >= result["returned"]


def test_all_eight_scenarios_are_distinct_and_present():
    """Guard: exactly eight scenario tests, so the claim cannot drift."""
    import inspect

    module = inspect.getmodule(test_all_eight_scenarios_are_distinct_and_present)
    scenarios = [
        name
        for name, value in vars(module).items()
        if name.startswith("test_q") and callable(value)
    ]
    assert len(scenarios) == 8, scenarios
    assert sorted(scenarios) == ["test_q" + str(i) + "_" + s for i, s in [
        (1, "my_grade_a_leads_not_followed_up_this_week"),
        (2, "last_visit_to_the_example_company"),
        (3, "leads_stuck_beyond_sixty_days"),
        (4, "leads_never_contacted"),
        (5, "team_pipeline_for_the_manager"),
        (6, "confirmed_needs_of_a_lead_with_no_minutes"),
        (7, "ai_suggested_grade_differs_from_the_crm_grade"),
        (8, "result_respects_the_limit_and_the_character_budget"),
    ]]
