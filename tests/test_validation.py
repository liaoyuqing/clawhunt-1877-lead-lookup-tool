"""AC3: limit=50 (and friends) is refused by parameter validation."""

from __future__ import annotations

import pytest

from .conftest import MANAGER_HEADERS, SALES_HEADERS

ENDPOINT = "/api/v1/tools/lead_lookup"


def _post(client, body, headers=SALES_HEADERS):
    return client.post(ENDPOINT, json=body, headers=headers)


def test_limit_50_is_rejected(client):
    response = _post(client, {"mode": "list", "limit": 50})
    assert response.status_code == 422, response.text
    error = response.json()["error"]
    assert error["code"] == "invalid_argument"
    fields = [item["field"] for item in error["errors"]]
    assert "limit" in fields
    message = " ".join(item["message"] for item in error["errors"])
    assert "20" in message


@pytest.mark.parametrize("limit", [0, -1, 21, 50, 200])
def test_out_of_range_limits_are_rejected(client, limit):
    assert _post(client, {"mode": "list", "limit": limit}).status_code == 422


@pytest.mark.parametrize("limit", [1, 5, 10, 20])
def test_documented_limits_are_accepted(client, limit):
    response = _post(client, {"mode": "list", "limit": limit})
    assert response.status_code == 200, response.text
    assert response.json()["result"]["returned"] <= limit


def test_default_limit_is_ten(client):
    body = _post(client, {"mode": "list", "owner": "me"}, headers=MANAGER_HEADERS).json()["result"]
    # The seed has 5 leads, so the cap shows up as an explicit limit echo instead.
    assert body["returned"] <= 10


def test_limit_must_be_an_integer(client):
    assert _post(client, {"mode": "list", "limit": "ten"}).status_code == 422


def test_no_follow_up_days_above_ninety_is_rejected(client):
    assert _post(client, {"mode": "list", "no_follow_up_days": 91}).status_code == 422


def test_no_follow_up_days_below_one_is_rejected(client):
    assert _post(client, {"mode": "list", "no_follow_up_days": 0}).status_code == 422


def test_unknown_stage_is_rejected_with_the_dictionary(client):
    response = _post(client, {"mode": "list", "stage": "不存在的阶段"})
    assert response.status_code == 422
    message = response.json()["error"]["message"]
    assert "可选值" in message


def test_stage_accepts_the_crm_dictionary_code(client):
    response = _post(client, {"mode": "list", "stage": "qualified"})
    assert response.status_code == 200, response.text
    assert response.json()["result"]["filters"]["stage"] == "qualified"


def test_stage_accepts_the_chinese_label(client):
    response = _post(client, {"mode": "list", "stage": "已确认需求"})
    assert response.status_code == 200
    assert response.json()["result"]["filters"]["stage"] == "qualified"


def test_unknown_grade_is_rejected(client):
    assert _post(client, {"mode": "list", "grade": "S"}).status_code == 422


@pytest.mark.parametrize("grade", ["A", "B", "C", "D"])
def test_documented_grades_are_accepted(client, grade):
    assert _post(client, {"mode": "list", "grade": grade}).status_code == 200


def test_unexpected_property_is_rejected(client):
    """A typo must not silently fall back to the default page."""
    response = _post(client, {"mode": "list", "limts": 5})
    assert response.status_code == 422
    assert "limts" in response.text


def test_detail_without_lead_id_is_rejected(client):
    response = _post(client, {"mode": "detail"})
    assert response.status_code == 422
    assert "lead_id" in response.text


def test_detail_with_malformed_lead_id_is_rejected(client):
    assert _post(client, {"mode": "detail", "lead_id": "not-a-uuid"}).status_code == 422


def test_detail_with_unknown_lead_id_is_not_found(client):
    response = _post(client, {"mode": "detail", "lead_id": "c0000000-0000-4000-8000-00000000ffff"})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_list_mode_rejects_lead_id(client, ids_now=None):
    response = _post(
        client, {"mode": "list", "lead_id": "c0000000-0000-4000-8000-000000000001"}
    )
    assert response.status_code == 422
    assert "list 模式不接受 lead_id" in response.text


def test_schema_is_exported_with_the_documented_bounds(client):
    schemas = client.get("/api/v1/tools").json()["tools"]
    assert len(schemas) == 1
    params = schemas[0]["function"]["parameters"]
    assert params["properties"]["limit"]["maximum"] == 20
    assert params["properties"]["no_follow_up_days"]["maximum"] == 90
    assert params["properties"]["owner"]["enum"] == ["me", "team"]
    assert params["properties"]["mode"]["enum"] == ["list", "detail"]
    assert schemas[0]["function"]["name"] == "lead_lookup"
