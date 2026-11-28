"""Registration, masking, budget and error-envelope contract checks."""

from __future__ import annotations

import json

from app.pii import mask_person
from app.tools.lead_lookup import TOOL_NAME, register_lead_lookup
from app.tools.registry import TOOL_REGISTRY, tool_schemas

from .conftest import SALES_HEADERS


def test_tool_is_registered_exactly_once():
    first = register_lead_lookup()
    second = register_lead_lookup()
    assert first is second
    assert TOOL_NAME in TOOL_REGISTRY
    assert len([s for s in tool_schemas() if s["function"]["name"] == TOOL_NAME]) == 1


def test_tool_is_declared_read_only():
    spec = register_lead_lookup()
    assert spec.read_only is True
    assert "crm" in spec.tags


def test_person_masking():
    assert mask_person("张明远") == "张**"
    assert mask_person("李宛") == "李*"
    assert mask_person("欧阳明月") == "欧**月"
    assert mask_person("") == ""


def test_health_endpoint_reports_stub_mode(client):
    body = client.get("/healthz").json()
    assert body["status"] == "ok"
    assert body["stubs"] is True
    assert body["missing_upstream_settings"] == []


def test_stage_dictionary_endpoint(client):
    stages = client.get("/api/v1/crm/stages").json()["stages"]
    codes = [item["code"] for item in stages]
    assert codes[0] == "new"
    assert "qualified" in codes
    assert len(codes) == 8


def test_error_envelope_shape(client):
    body = client.post("/api/v1/tools/lead_lookup", json={"mode": "list", "limit": 50}, headers=SALES_HEADERS).json()
    assert set(body) == {"error"}
    assert body["error"]["code"] == "invalid_argument"
    assert "message" in body["error"]


def test_detail_payload_has_no_owner_field(client, ids):
    """The detail view must not leak the internal owner id."""
    body = client.post(
        "/api/v1/tools/lead_lookup",
        json={"mode": "detail", "lead_id": str(ids["nova"])},
        headers=SALES_HEADERS,
    ).json()["result"]
    text = json.dumps(body, ensure_ascii=False)
    assert "owner_user_id" not in text
    assert str(ids["sales1"]) not in text
