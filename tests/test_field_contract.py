"""Field-level contract: what a row must carry, and that grade/stage really filter.

The ticket lists the exact fields of a list row and of a detail answer. These
tests pin those fields down so a refactor cannot quietly drop "下一步待办" or the
confirmed note's next step, and they prove grade / stage filtering narrows the
result set instead of being accepted and ignored.
"""

from __future__ import annotations

import pytest

from .conftest import MANAGER_HEADERS, SALES_HEADERS

LIST_KEYS = {"lead_id", "company", "grade", "stage", "last_contact_at", "no_follow_up_days", "next_action"}


def post(client, body, headers=SALES_HEADERS):
    response = client.post("/api/v1/tools/lead_lookup", json=body, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["result"]


def test_list_rows_carry_every_documented_field(client):
    result = post(client, {"mode": "list", "owner": "me", "limit": 20})
    assert result["leads"], "seed must produce at least one row"
    for row in result["leads"]:
        assert set(row) == LIST_KEYS, set(row)
        assert row["lead_id"] and row["company"] and row["next_action"]
        assert row["grade"] in {"A", "B", "C", "D"}
        assert isinstance(row["stage"], str) and row["stage"]


@pytest.mark.parametrize("grade", ["A", "B", "C", "D"])
def test_grade_filter_narrows_to_that_grade_only(client, grade):
    result = post(client, {"mode": "list", "owner": "team", "limit": 20}, MANAGER_HEADERS)
    assert result["leads"]
    filtered = post(client, {"mode": "list", "owner": "team", "grade": grade, "limit": 20}, MANAGER_HEADERS)
    assert all(row["grade"] == grade for row in filtered["leads"])
    assert filtered["total_matched"] <= result["total_matched"]
    assert filtered["filters"]["grade"] == grade


def test_stage_filter_narrows_to_that_stage_only(client):
    result = post(client, {"mode": "list", "owner": "team", "stage": "qualified", "limit": 20}, MANAGER_HEADERS)
    assert result["filters"]["stage"] == "qualified"
    assert result["leads"]
    assert {row["stage"] for row in result["leads"]} == {"qualified"}
    companies = [row["company"] for row in result["leads"]]
    assert companies == ["示例科技有限公司"]


def test_grade_and_stage_combine(client):
    both = post(
        client,
        {"mode": "list", "owner": "team", "grade": "A", "stage": "proposal", "limit": 20},
        MANAGER_HEADERS,
    )
    assert {row["company"] for row in both["leads"]} == {"松间文化传播"}
    assert both["filters"] == {"grade": "A", "stage": "proposal", "no_follow_up_days": None}


def test_detail_carries_follow_up_summary_and_next_step(client, ids):
    result = post(client, {"mode": "detail", "lead_id": str(ids["nova"])})
    follow_ups = result["recent_follow_ups"]
    assert len(follow_ups) == 3
    for item in follow_ups:
        assert set(item) == {"happened_at", "channel", "summary", "next_step"}
        assert item["summary"] and isinstance(item["next_step"], str)


def test_detail_carries_the_confirmed_note_needs_and_next_step(client, ids):
    result = post(client, {"mode": "detail", "lead_id": str(ids["nova"])})
    note = result["confirmed_note"]
    assert set(note) == {"held_at", "confirmed_at", "needs", "next_step"}
    assert "固定会议室档期" in note["needs"]
    assert note["next_step"] == "联合方案里写清档期与名额"
    assert note["confirmed_at"] is not None


def test_detail_lead_block_carries_basic_information(client, ids):
    lead = post(client, {"mode": "detail", "lead_id": str(ids["nova"])})["lead"]
    assert set(lead) == {
        "lead_id", "company", "grade", "stage", "source",
        "last_contact_at", "next_action", "contact",
    }
    assert lead["company"] == "示例科技有限公司"
    assert lead["contact"]["x-pii"] is True
