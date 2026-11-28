"""AC2: an unconfirmed minutes draft never appears in a detail result."""

from __future__ import annotations

from sqlalchemy import select

from app.models import MeetingNote

from .conftest import MANAGER_HEADERS, SALES_HEADERS


def _detail(client, lead_id, headers=SALES_HEADERS):
    response = client.post(
        "/api/v1/tools/lead_lookup",
        json={"mode": "detail", "lead_id": str(lead_id)},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    return response.json()["result"]


def test_detail_returns_confirmed_note_fields(client, ids):
    result = _detail(client, ids["nova"])
    note = result["confirmed_note"]
    assert note is not None
    assert "固定会议室档期" in note["needs"]
    assert note["confirmed_at"] is not None


def test_draft_marker_never_reaches_the_result(client, ids):
    result = _detail(client, ids["nova"])
    body = str(result)
    assert "AI 草稿" not in body
    assert "未复核" not in body
    assert "续约意向书" not in body


def test_draft_only_lead_returns_no_confirmed_note(client, ids):
    # 环轨数据 has a draft minutes row and no confirmed one at all.
    result = _detail(client, ids["orbit"])
    assert result["confirmed_note"] is None
    assert "未确认草稿" in result["confirmed_note_note"]
    assert "草稿" not in str(result.get("confirmed_note"))


def test_database_really_holds_a_draft_for_that_lead(session, ids):
    """Negative control: proves the previous assertion is not vacuous."""
    drafts = session.scalars(
        select(MeetingNote).where(
            MeetingNote.lead_id == ids["nova"], MeetingNote.status == "draft"
        )
    ).all()
    assert len(drafts) == 1
    assert "AI 草稿" in drafts[0].needs


def test_client_layer_filters_drafts_before_presentation(session, ids):
    """The filter lives in the query, so presentation code cannot leak a draft."""
    from app.clients.crm import CrmClient
    from app.config import Settings

    crm = CrmClient(session, Settings.from_env())
    note = crm.fetch_latest_confirmed_note(ids["nova"])
    assert note is not None and note.status == "confirmed"
    confirmed = crm.list_notes(ids["nova"])
    assert [n.status for n in confirmed] == ["confirmed"]
    everything = crm.list_notes(ids["nova"], include_drafts=True)
    assert {n.status for n in everything} == {"confirmed", "draft"}


def test_detail_shows_at_most_three_follow_ups(client, ids):
    result = _detail(client, ids["nova"])
    assert len(result["recent_follow_ups"]) <= 3
    stamps = [item["happened_at"] for item in result["recent_follow_ups"]]
    assert stamps == sorted(stamps, reverse=True)


def test_follow_up_summaries_are_truncated_not_dropped(client, ids):
    result = _detail(client, ids["nova"])
    assert len(result["recent_follow_ups"]) == 3
    for item in result["recent_follow_ups"]:
        assert len(item["summary"]) <= 91


def test_contact_name_is_masked_and_marked_pii(client, ids):
    result = _detail(client, ids["nova"])
    contact = result["lead"]["contact"]
    assert contact["x-pii"] is True
    assert contact["value"] == "张**"
    assert "张明远" not in str(result)


def test_result_stays_under_the_character_budget(client, ids):
    import json

    result = _detail(client, ids["nova"])
    assert len(json.dumps(result, ensure_ascii=False, separators=(",", ":"))) <= 3000


def test_manager_sees_the_same_confirmed_note(client, ids):
    result = _detail(client, ids["nova"], headers=MANAGER_HEADERS)
    assert result["confirmed_note"]["needs"].startswith("需要可容纳 40 人")
