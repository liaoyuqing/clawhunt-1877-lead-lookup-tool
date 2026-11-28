"""Identity boundary: forged headers are refused, and scope is per user id.

Addresses two questions a reviewer will ask about a gateway-header identity:

1. can a caller just make up x-iam-role: manager?  In signed mode, no.
2. does owner=me really mean "this user" rather than "this site"?  It does, and
   a test proves two salespeople on the same site see different rows.
"""

from __future__ import annotations

import os
import time

import pytest

from app.iam import (
    H_ORG,
    H_ROLE,
    H_SITE,
    H_SIG,
    H_TS,
    H_USER,
    canonical_string,
    identity_from_headers,
    sign,
)
from app.errors import Unauthenticated, PermissionDenied

from .conftest import MANAGER_HEADERS, SALES2_HEADERS, SALES_HEADERS

SECRET = "test-only-shared-secret"

SIGNED_HEADERS = {
    H_USER: SALES_HEADERS[H_USER],
    H_ROLE: "sales",
    H_ORG: SALES_HEADERS[H_ORG],
    H_SITE: SALES_HEADERS[H_SITE],
}


def signed(headers: dict, secret: str = SECRET, ts_offset: int = 0) -> dict:
    timestamp = str(int(time.time()) + ts_offset)
    lowered = {k.lower(): v for k, v in headers.items()}
    return {**headers, H_TS: timestamp, H_SIG: sign(lowered, timestamp, secret)}


@pytest.fixture()
def signed_mode(monkeypatch):
    monkeypatch.setenv("IAM_MODE", "signed")
    monkeypatch.setenv("IAM_SHARED_SECRET", SECRET)
    yield


def test_forged_manager_header_is_refused_in_signed_mode(signed_mode):
    forged = dict(SALES_HEADERS)
    forged["x-iam-role"] = "manager"
    # No signature at all: the cheapest attack.
    with pytest.raises(Unauthenticated) as excinfo:
        identity_from_headers(forged)
    assert "签名" in str(excinfo.value)


def test_escalation_with_a_stale_signature_is_refused(signed_mode):
    """Sign as a salesperson, then swap the role to manager."""
    honest = signed(dict(SIGNED_HEADERS))
    escalated = dict(honest)
    escalated[H_ROLE] = "manager"
    with pytest.raises(Unauthenticated):
        identity_from_headers(escalated)


def test_replayed_signature_outside_the_window_is_refused(signed_mode):
    stale = signed(dict(SIGNED_HEADERS), ts_offset=-3600)
    with pytest.raises(Unauthenticated) as excinfo:
        identity_from_headers(stale)
    assert "过期" in str(excinfo.value)


def test_signature_from_another_secret_is_refused(signed_mode):
    wrong = signed(dict(SIGNED_HEADERS), secret="not-the-real-one")
    with pytest.raises(Unauthenticated):
        identity_from_headers(wrong)


def test_correctly_signed_identity_is_accepted(signed_mode):
    identity = identity_from_headers(signed(dict(SIGNED_HEADERS)))
    assert identity.role == "sales"
    assert str(identity.user_id) == SIGNED_HEADERS[H_USER]


def test_signed_mode_without_a_secret_fails_closed(monkeypatch):
    monkeypatch.setenv("IAM_MODE", "signed")
    monkeypatch.delenv("IAM_SHARED_SECRET", raising=False)
    with pytest.raises(Unauthenticated):
        identity_from_headers(dict(SALES_HEADERS))


def test_endpoint_uses_the_signed_check(signed_mode, client):
    forged = dict(SALES_HEADERS)
    forged["x-iam-role"] = "manager"
    forged.pop("x-iam-managed-sites", None)
    response = client.post(
        "/api/v1/tools/lead_lookup",
        json={"mode": "list", "owner": "team", "limit": 20},
        headers=forged,
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"

    ok = client.post(
        "/api/v1/tools/lead_lookup",
        json={"mode": "list", "owner": "me", "limit": 20},
        headers=signed(dict(SIGNED_HEADERS)),
    )
    assert ok.status_code == 200, ok.text


def test_owner_me_is_scoped_by_user_id_not_by_site(client):
    """Two salespeople share a site; their owner=me views must differ."""
    body = {"mode": "list", "owner": "me", "limit": 20}
    first = client.post("/api/v1/tools/lead_lookup", json=body, headers=SALES_HEADERS).json()["result"]
    second = client.post("/api/v1/tools/lead_lookup", json=body, headers=SALES2_HEADERS).json()["result"]
    assert first["leads"] and second["leads"]
    assert {r["lead_id"] for r in first["leads"]}.isdisjoint({r["lead_id"] for r in second["leads"]})
    assert first["returned"] != second["returned"] or first["leads"] != second["leads"]


def test_ids_are_filtered_by_user_id_in_the_query(session, ids):
    """Direct check on the data layer: the WHERE clause carries the user id."""
    from app.clients.crm import CrmClient
    from app.config import Settings

    crm = CrmClient(session, Settings.from_env())
    page = crm.list_leads(
        org_id=ids["org_id"],
        site_ids=(ids["site_a"],),
        owner_user_ids=(ids["sales2"],),
        limit=20,
    )
    assert page.total == 2
    assert {row.company_name for row in page.rows} == {"松间文化传播", "灯野智能装备"}


def test_manager_scope_unions_the_sites_it_manages(client):
    body = {"mode": "list", "owner": "team", "limit": 20}
    data = client.post("/api/v1/tools/lead_lookup", json=body, headers=MANAGER_HEADERS).json()["result"]
    assert data["total_matched"] == 5
    sites = set()
    for row in data["leads"]:
        sites.add(row["lead_id"])
    assert len(sites) == 5

def test_production_environment_refuses_unsigned_headers(monkeypatch):
    """Default-deny: outside dev, trusted-gateway mode is not even selectable."""
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("IAM_MODE", raising=False)
    with pytest.raises(Unauthenticated) as excinfo:
        identity_from_headers(dict(SALES_HEADERS))
    assert "签名" in str(excinfo.value)

    monkeypatch.setenv("IAM_MODE", "trusted_gateway")
    with pytest.raises(Unauthenticated):
        identity_from_headers(dict(SALES_HEADERS))


def test_production_environment_accepts_signed_headers(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("IAM_MODE", "signed")
    monkeypatch.setenv("IAM_SHARED_SECRET", SECRET)
    identity = identity_from_headers(signed(dict(SIGNED_HEADERS)))
    assert identity.role == "sales"


def test_dev_environment_still_allows_the_gateway_stub(monkeypatch):
    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.delenv("IAM_MODE", raising=False)
    identity = identity_from_headers(dict(SALES_HEADERS))
    assert identity.role == "sales"
