"""Reverse controls: prove the AC assertions can actually go red.

A green suite only shows the code does not crash. These tests build a
deliberately broken variant of the same code path and assert the AC assertion
would fail on it, so the passing suite cannot be vacuous.
"""

from __future__ import annotations

import json

from app.clients.crm import CrmClient
from app.config import Settings
from app.presenter import detail_payload
from app.tools.lead_lookup import LeadLookupService
from app.tools.schema_lead_lookup import LeadLookupParams

from .conftest import SALES_HEADERS


class LeakyCrmClient(CrmClient):
    """Broken variant: returns the newest minutes whatever its status."""

    def fetch_latest_confirmed_note(self, lead_id):
        notes = self.list_notes(lead_id, include_drafts=True)
        return notes[0] if notes else None


class DowngradingService(LeadLookupService):
    """Broken variant: a salesperson asking for the team is silently given their own rows."""

    def _scope(self, params):
        return (self.identity.site_id,), (self.identity.user_id,)


def test_broken_minutes_filter_would_be_caught(session, ids):
    settings = Settings.from_env()
    crm = CrmClient(session, settings)
    lead = crm.fetch_lead(ids["nova"], org_id=ids["org_id"])
    assert lead is not None

    leaky = LeakyCrmClient(session, settings)
    note = leaky.fetch_latest_confirmed_note(ids["nova"])
    payload = detail_payload(
        lead=lead, follow_ups=[], note=note, assessment=None, budget=3000
    )
    rendered = json.dumps(payload, ensure_ascii=False)
    # The real assertion in test_confirmed_minutes must fail on this payload:
    assert "AI 草稿" in rendered or "未复核" in rendered

    good = crm.fetch_latest_confirmed_note(ids["nova"])
    clean = detail_payload(
        lead=lead, follow_ups=[], note=good, assessment=None, budget=3000
    )
    assert "AI 草稿" not in json.dumps(clean, ensure_ascii=False)


def test_silent_downgrade_would_be_caught(client, session, ids):
    from app.iam import identity_from_headers

    identity = identity_from_headers(SALES_HEADERS)
    broken = DowngradingService(session, Settings.from_env(), identity)
    params = LeadLookupParams(mode="list", owner="team", limit=20)
    # The broken service answers 200-style instead of raising, so the AC1 test
    # (which asserts a 403 permission_denied) would definitely go red on it.
    result = broken.run(params)
    assert result["mode"] == "list"
    assert result["owner"] == "team"
    companies = {row["company"] for row in result["leads"]}
    assert "松间文化传播" not in companies  # silently narrowed, no error raised
    assert any(row["lead_id"] for row in result["leads"])


def test_limit_boundary_is_enforced_by_the_model_not_the_handler(client):
    """If validation were removed from the schema, 50 would reach the query."""
    from pydantic import ValidationError

    import pytest

    with pytest.raises(ValidationError):
        LeadLookupParams(mode="list", limit=50)
    # And the same value is still refused over HTTP, i.e. the model is wired in.
    response = client.post(
        "/api/v1/tools/lead_lookup", json={"mode": "list", "limit": 50}, headers=SALES_HEADERS
    )
    assert response.status_code == 422
