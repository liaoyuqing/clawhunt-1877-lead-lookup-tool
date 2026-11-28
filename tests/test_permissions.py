"""AC1: owner=team is refused for a salesperson and honoured for a manager."""

from __future__ import annotations

import pytest

from .conftest import MANAGER_HEADERS, SALES2_HEADERS, SALES_HEADERS

TEAM_BODY = {"mode": "list", "owner": "team", "limit": 20}


def test_salesperson_owner_team_is_rejected(client):
    response = client.post("/api/v1/tools/lead_lookup", json=TEAM_BODY, headers=SALES_HEADERS)
    assert response.status_code == 403, response.text
    error = response.json()["error"]
    assert error["code"] == "permission_denied"
    assert error["field"] == "owner"
    assert error["role"] == "sales"
    assert error["allowed_owners"] == ["me"]
    # A refusal must not be dressed up as an empty result set.
    assert "leads" not in response.json()


def test_salesperson_owner_team_carries_actionable_hint(client):
    response = client.post("/api/v1/tools/lead_lookup", json=TEAM_BODY, headers=SALES_HEADERS)
    hint = response.json()["error"]["hint"]
    assert "owner=me" in hint


def test_manager_owner_team_returns_team_rows(client):
    response = client.post("/api/v1/tools/lead_lookup", json=TEAM_BODY, headers=MANAGER_HEADERS)
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    assert result["mode"] == "list"
    assert result["owner"] == "team"
    assert result["returned"] >= 4
    owners = {row["lead_id"] for row in result["leads"]}
    assert len(owners) == result["returned"]


def test_manager_team_scope_includes_both_salespeople(client):
    body = {"mode": "list", "owner": "team", "limit": 20}
    data = client.post("/api/v1/tools/lead_lookup", json=body, headers=MANAGER_HEADERS).json()["result"]
    companies = {row["company"] for row in data["leads"]}
    # sales1 owns 示例科技 / 环轨数据 / 港屿物流, sales2 owns 松间文化 / 灯野智能
    assert {"示例科技有限公司", "松间文化传播", "灯野智能装备"} <= companies


def test_manager_me_returns_only_own_rows(client):
    body = {"mode": "list", "owner": "me", "limit": 20}
    data = client.post("/api/v1/tools/lead_lookup", json=body, headers=MANAGER_HEADERS).json()["result"]
    assert data["leads"] == []
    assert data["total_matched"] == 0


def test_salesperson_me_does_not_see_colleague_lead(client):
    body = {"mode": "list", "owner": "me", "limit": 20}
    data = client.post("/api/v1/tools/lead_lookup", json=body, headers=SALES_HEADERS).json()["result"]
    companies = {row["company"] for row in data["leads"]}
    assert "示例科技有限公司" in companies
    assert "松间文化传播" not in companies
    assert "灯野智能装备" not in companies


def test_second_salesperson_sees_only_own_rows(client):
    body = {"mode": "list", "owner": "me", "limit": 20}
    data = client.post("/api/v1/tools/lead_lookup", json=body, headers=SALES2_HEADERS).json()["result"]
    companies = {row["company"] for row in data["leads"]}
    assert companies == {"松间文化传播", "灯野智能装备"}


def test_detail_of_colleague_lead_is_rejected_for_salesperson(client, ids):
    body = {"mode": "detail", "lead_id": str(ids["pine"])}
    response = client.post("/api/v1/tools/lead_lookup", json=body, headers=SALES_HEADERS)
    assert response.status_code == 403
    assert response.json()["error"]["field"] == "lead_id"


def test_detail_of_colleague_lead_is_allowed_for_manager(client, ids):
    body = {"mode": "detail", "lead_id": str(ids["pine"])}
    response = client.post("/api/v1/tools/lead_lookup", json=body, headers=MANAGER_HEADERS)
    assert response.status_code == 200, response.text
    assert response.json()["result"]["lead"]["company"] == "松间文化传播"


def test_missing_identity_headers_are_rejected(client):
    response = client.post("/api/v1/tools/lead_lookup", json={"mode": "list"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


def test_detail_owner_team_is_rejected_by_schema(client, ids):
    body = {"mode": "detail", "lead_id": str(ids["nova"]), "owner": "team"}
    response = client.post("/api/v1/tools/lead_lookup", json=body, headers=MANAGER_HEADERS)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_argument"


@pytest.mark.parametrize("owner", ["me", "team"])
def test_owner_enum_only_accepts_documented_values(client, owner):
    body = {"mode": "list", "owner": owner, "limit": 5}
    response = client.post("/api/v1/tools/lead_lookup", json=body, headers=MANAGER_HEADERS)
    assert response.status_code == 200


def test_owner_outside_enum_is_rejected(client):
    body = {"mode": "list", "owner": "all", "limit": 5}
    response = client.post("/api/v1/tools/lead_lookup", json=body, headers=SALES_HEADERS)
    assert response.status_code == 422
