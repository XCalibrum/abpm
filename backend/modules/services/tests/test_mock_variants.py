# SPDX-License-Identifier: LicenseRef-ABPM
"""Przykłady MOCK: generowane z importu swaggera i nazwane warianty (sukces, odrzucone, błąd) z regułą i wyborem."""

from __future__ import annotations

from modules.services.examples import example_for
from modules.services.importer import import_openapi

DOC = {
    "openapi": "3.0.1",
    "info": {"title": "Demo"},
    "servers": [{"url": "https://demo.example.com/api"}],
    "paths": {
        "/orders/{id}": {
            "get": {
                "operationId": "getOrder",
                "parameters": [
                    {"name": "id", "in": "path", "required": True, "schema": {"type": "string"}}
                ],
                "responses": {
                    "200": {
                        "content": {
                            "application/json": {"schema": {"$ref": "#/components/schemas/Order"}}
                        }
                    },
                    "404": {
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "properties": {"message": {"type": "string"}},
                                },
                                "example": {"message": "Brak"},
                            }
                        }
                    },
                },
            }
        }
    },
    "components": {
        "schemas": {
            "Order": {
                "type": "object",
                "properties": {
                    "id": {"type": "string", "format": "uuid"},
                    "status": {"type": "string", "enum": ["NEW", "DONE"]},
                    "total": {"type": "number", "example": 12.5},
                    "lines": {
                        "type": "array",
                        "items": {"type": "object", "properties": {"sku": {"type": "string"}}},
                    },
                },
            }
        }
    },
}


def test_import_builds_response_and_error_examples_from_schema():
    op = import_openapi(DOC)["operations"]["get_order"]
    assert op["response_example"] == {
        "id": "00000000-0000-0000-0000-000000000000",
        "status": "NEW",
        "total": 12.5,
        "lines": [{"sku": "string"}],
    }
    assert op["error_example"] == {"message": "Brak"}
    assert op["response_schema"]["properties"]["status"]["enum"] == ["NEW", "DONE"]


def test_example_builder_is_bounded_and_handles_cycles_of_depth():
    deep: dict = {"type": "object"}
    for _ in range(20):
        deep = {"type": "object", "properties": {"x": deep}}
    assert example_for(deep) is not None
    assert example_for(None) is None


async def _mock_service(client, examples: list[dict], active: dict | None = None) -> dict:
    svc = (
        await client.post(
            "/api/services",
            json={"name": "Mock kredytów", "base_url": "https://credit.example.com/api"},
        )
    ).json()
    op = {
        "title": "Kredyt",
        "method": "POST",
        "path": "/credit",
        "body_schema": {"type": "object", "properties": {"AmountCreditLimit": {"type": "string"}}},
        "mock_examples": examples,
    }
    r = await client.post(
        f"/api/services/{svc['id']}/operations", json={"name": "credit", "operation": op}
    )
    assert r.status_code in (200, 201), r.text
    settings = {**svc["settings"], "mock": True, **({"mock_active": active} if active else {})}
    r = await client.patch(f"/api/services/{svc['id']}", json={"settings": settings})
    assert r.status_code == 200, r.text
    return svc


async def _call(client, svc, amount: str) -> dict:
    r = await client.post(
        f"/api/services/{svc['id']}/operations/credit/call",
        json={"args": {"body": {"AmountCreditLimit": amount}}},
    )
    assert r.status_code == 200, r.text
    return r.json()


EXAMPLES = [
    {"name": "zaakceptowany", "body": {"RequestStatus": "20"}},
    {
        "name": "odrzucony",
        "body": {"RequestStatus": "90"},
        "when_field": "body.AmountCreditLimit",
        "when_equals": "2000.00",
    },
    {"name": "błąd 500", "status": 500, "body": {"message": "awaria"}},
]


async def test_first_example_by_default_and_rule_picks_matching_one(client):
    svc = await _mock_service(client, EXAMPLES)
    assert (await _call(client, svc, "100"))["body"] == {"RequestStatus": "20"}
    declined = await _call(client, svc, "2000.00")
    assert declined["body"] == {"RequestStatus": "90"} and declined["ok"]


async def test_active_example_from_settings_wins_and_error_status_is_not_ok(client):
    svc = await _mock_service(client, EXAMPLES, {"credit": "błąd 500"})
    result = await _call(client, svc, "2000.00")
    assert result["status"] == 500 and result["ok"] is False
    assert result["body"] == {"message": "awaria"}


async def test_example_names_must_be_unique(client):
    svc = (
        await client.post(
            "/api/services", json={"name": "Mock dup", "base_url": "https://x.example.com/api"}
        )
    ).json()
    op = {"title": "X", "path": "/x", "mock_examples": [{"name": "a"}, {"name": "a"}]}
    r = await client.post(
        f"/api/services/{svc['id']}/operations", json={"name": "x", "operation": op}
    )
    assert r.status_code == 422


async def test_mock_result_is_marked_for_the_agent(client, container):
    from modules.mcp_gateway.server import _text_result

    svc = await _mock_service(client, EXAMPLES)
    result = await container.services.call(
        svc["id"], "credit", {"body": {}}, actor_type="agent", actor_id="t"
    )
    assert result["mock"] is True and result["mock_example"] == "zaakceptowany"
    marked = _text_result({"status": 200, "mock": True}, is_error=False)
    assert marked["content"][0]["text"].count("mock") == 1
