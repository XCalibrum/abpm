# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import json

import httpx
import pytest
from sqlalchemy import select

from app.core.outbound import HttpFactory
from modules.audit import AuditLog

SPEC = {
    "openapi": "3.0.0",
    "info": {"title": "Zadania"},
    "servers": [{"url": "https://tasks.example.com/api"}],
    "paths": {
        "/tasks/{id}": {
            "get": {
                "operationId": "getTask",
                "parameters": [
                    {"name": "id", "in": "path", "required": True, "schema": {"type": "string"}},
                    {
                        "name": "fields",
                        "in": "query",
                        "schema": {"type": "array", "items": {"type": "string"}},
                    },
                ],
            }
        },
        "/tasks": {
            "post": {
                "operationId": "createTask",
                "requestBody": {"content": {"application/json": {"schema": {"type": "object"}}}},
            }
        },
    },
}


@pytest.fixture
def remote(container):
    """Atrapa serwera usługi: zapisuje żądania, odpowiada wg ścieżki."""
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path == "/spec.json":
            return httpx.Response(200, json=SPEC)
        if request.url.path == "/moved":
            return httpx.Response(302, headers={"Location": "https://evil"})
        if request.url.path.startswith("/api/tasks/"):
            if request.headers.get("authorization") != "Bearer tok-123":
                return httpx.Response(401, json={"error": "unauthorized"})
            return httpx.Response(
                200, json={"id": request.url.path.rsplit("/", 1)[-1], "title": "A"}
            )
        if request.url.path == "/api/tasks":
            return httpx.Response(201, json={"created": json.loads(request.content)})
        if request.url.path == "/api":
            return httpx.Response(200 if request.headers.get("authorization") else 401)
        return httpx.Response(404)

    container.services.http = HttpFactory(transport=httpx.MockTransport(handler))
    return seen


async def _credential(client, token="tok-123"):
    r = await client.post(
        "/api/credentials",
        json={"name": "Zadania token", "kind": "bearer", "secret": {"token": token}},
    )
    return r.json()["id"]


async def _create(client, **extra):
    body = {"source": {"text": json.dumps(SPEC)}, **extra}
    r = await client.post("/api/services", json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def test_preview_from_url_lists_operations_without_creating(client, remote):
    r = await client.post(
        "/api/services/import/preview", json={"url": "https://tasks.example.com/spec.json"}
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["title"] == "Zadania" and body["base_url"] == "https://tasks.example.com/api"
    assert [(o["name"], o["read_only"]) for o in body["operations"]] == [
        ("get_task", True),
        ("create_task", False),
    ]
    assert (await client.get("/api/services")).json()["total"] == 0


async def test_preview_refuses_redirects_and_local_addresses(client, remote):
    r = await client.post(
        "/api/services/import/preview", json={"url": "https://tasks.example.com/moved"}
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "services.fetch_redirect"
    r = await client.post("/api/services/import/preview", json={"url": "file:///etc/passwd"})
    assert r.status_code == 422


async def test_preview_blocks_loopback_with_real_policy(client, container):
    r = await client.post(
        "/api/services/import/preview", json={"url": "http://127.0.0.1:9/spec.json"}
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "services.fetch_denied"


async def test_create_defaults_name_and_address_from_definition_and_audits(
    client, container, remote
):
    svc = await _create(client, disabled=["create_task"])
    assert svc["name"] == "Zadania" and svc["base_url"] == "https://tasks.example.com/api"
    assert svc["settings"] == {
        "active_environment": "test",
        "mock": False,
        "mock_active": {},
        "external_data": False,
        "headers": {},
        "environments": {
            "test": {
                "base_url": "https://tasks.example.com/api",
                "credential_id": None,
                "enabled": True,
            },
            "integration": {"base_url": None, "credential_id": None, "enabled": False},
            "preproduction": {"base_url": None, "credential_id": None, "enabled": False},
            "production": {"base_url": None, "credential_id": None, "enabled": False},
        },
    }
    ops = {o["name"]: o for o in svc["operations"]}
    assert ops["get_task"]["enabled"] and not ops["create_task"]["enabled"]
    assert ops["get_task"]["input_schema"]["required"] == ["id"]
    async with container.db.sessionmaker() as s:
        assert await s.scalar(select(AuditLog.action).where(AuditLog.action == "service.create"))
    r = await client.post("/api/services", json={"source": {"text": json.dumps(SPEC)}})
    assert r.status_code == 409


async def test_call_operation_applies_credential_encodes_path_and_audits(client, container, remote):
    cred = await _credential(client)
    svc = await _create(client, credential_id=cred)
    r = await client.post(
        f"/api/services/{svc['id']}/operations/get_task/call",
        json={"args": {"id": "a/b c", "fields": ["x", "y"]}},
    )
    assert r.status_code == 200, r.text
    assert r.json()["ok"] and r.json()["body"]["title"] == "A"
    req = remote[-1]
    assert req.url.raw_path == b"/api/tasks/a%2Fb%20c?fields=x&fields=y"
    r = await client.post(
        f"/api/services/{svc['id']}/operations/create_task/call", json={"args": {"body": {"t": 1}}}
    )
    assert r.json()["status"] == 201 and r.json()["body"] == {"created": {"t": 1}}
    async with container.db.sessionmaker() as s:
        calls = list(await s.scalars(select(AuditLog).where(AuditLog.action == "service.call")))
        used = await s.scalar(select(AuditLog).where(AuditLog.action == "credential.use"))
    assert len(calls) == 2 and calls[0].data["operation"] in {"get_task", "create_task"}
    assert used is not None and "tok-123" not in json.dumps([c.data for c in calls])


async def test_missing_required_argument_and_disabled_operation(client, remote):
    svc = await _create(client, disabled=["create_task"])
    r = await client.post(f"/api/services/{svc['id']}/operations/get_task/call", json={"args": {}})
    assert r.status_code == 422 and "„id”" in r.json()["error"]["message"]
    r = await client.post(
        f"/api/services/{svc['id']}/operations/get_task/call", json={"args": {"id": "1", "x": 1}}
    )
    assert r.status_code == 422 and "Nieznany parametr" in r.json()["error"]["message"]
    r = await client.post(
        f"/api/services/{svc['id']}/operations/create_task/call", json={"args": {}}
    )
    assert r.status_code == 409


async def test_connection_test_reports_missing_and_rejected_credentials(client, remote):
    svc = await _create(client)
    r = (await client.post(f"/api/services/{svc['id']}/test")).json()
    assert not r["ok"] and r["status"] == 401 and "Dodaj poświadczenie" in r["message"]
    cred = await _credential(client)
    await client.patch(f"/api/services/{svc['id']}", json={"credential_id": cred})
    r = (await client.post(f"/api/services/{svc['id']}/test")).json()
    assert r["ok"] and r["message"] == "Połączenie działa."


async def test_bad_environment_address_points_at_that_environment_field(client, remote):
    svc = await _create(client)
    r = await client.patch(
        f"/api/services/{svc['id']}",
        json={
            "settings": {
                "active_environment": "test",
                "environments": {
                    "test": {"base_url": "https://tasks.example.com/api", "credential_id": None},
                    "production": {"base_url": "zly adres", "credential_id": None},
                },
            }
        },
    )
    assert r.status_code == 422
    assert [i["path"] for i in r.json()["error"]["issues"]] == [
        "settings.environments.production.base_url"
    ]


async def test_environment_switch_uses_its_url_and_credential(client, remote):
    test_credential = await _credential(client)
    production_credential = (
        await client.post(
            "/api/credentials",
            json={
                "name": "Zadania produkcja token",
                "kind": "bearer",
                "secret": {"token": "tok-123"},
            },
        )
    ).json()["id"]
    svc = await _create(
        client,
        credential_id=test_credential,
        settings={
            "active_environment": "test",
            "environments": {
                "test": {
                    "base_url": "https://tasks.example.com/api",
                    "credential_id": test_credential,
                },
                "production": {
                    "base_url": "https://prod.example.com/api",
                    "credential_id": production_credential,
                },
            },
        },
    )
    switched = await client.patch(
        f"/api/services/{svc['id']}",
        json={
            "settings": {
                "active_environment": "production",
                "environments": {
                    "test": {
                        "base_url": "https://tasks.example.com/api",
                        "credential_id": test_credential,
                    },
                    "production": {
                        "base_url": "https://prod.example.com/api",
                        "credential_id": production_credential,
                    },
                },
            }
        },
    )
    assert switched.json()["base_url"] == "https://prod.example.com/api"
    assert switched.json()["credential_id"] == production_credential
    result = await client.post(
        f"/api/services/{svc['id']}/operations/get_task/call",
        json={"args": {"id": "prod-1"}},
    )
    assert result.status_code == 200 and result.json()["ok"]
    assert remote[-1].url.host == "prod.example.com"
    assert remote[-1].headers["authorization"] == "Bearer tok-123"
    blocked = await client.delete(f"/api/credentials/{test_credential}")
    assert blocked.status_code == 409 and "Zadania" in blocked.json()["error"]["message"]


async def test_create_manual_service_operation_and_publish_response_contract(client, remote):
    credential = await _credential(client)
    svc_response = await client.post(
        "/api/services",
        json={
            "name": "Ręczne API",
            "base_url": "https://tasks.example.com/api",
            "credential_id": credential,
        },
    )
    assert svc_response.status_code == 201, svc_response.text
    svc = svc_response.json()
    assert svc["format"] == "manual" and svc["operations"] == []

    operation = {
        "title": "Pobierz zadanie",
        "description": "Pobiera jedno zadanie.",
        "protocol": "rest",
        "method": "GET",
        "path": "/tasks/{id}",
        "params": [
            {
                "name": "id",
                "location": "path",
                "required": True,
                "schema": {"type": "string"},
            }
        ],
        "response_schema": {
            "type": "object",
            "properties": {"id": {"type": "string"}, "title": {"type": "string"}},
        },
        "response_example": {"id": "42", "title": "Zadanie"},
        "error_schema": {
            "type": "object",
            "properties": {"error": {"type": "string"}},
        },
        "error_example": {"error": "Nie znaleziono zadania"},
    }
    created = await client.post(
        f"/api/services/{svc['id']}/operations",
        json={"name": "get_task_manual", "operation": operation},
    )
    assert created.status_code == 201, created.text
    saved = created.json()["operations"][0]
    assert saved["response_schema"] == operation["response_schema"]
    assert saved["error_example"] == operation["error_example"]

    tools = (await client.get("/api/mcp/tools")).json()["items"]
    tool = next(item for item in tools if item["operation"] == "get_task_manual")
    assert "Odpowiedź poprawna" in tool["description"]
    assert "Zadanie" in tool["description"]
    assert "Odpowiedź błędna" in tool["description"]
    assert "Nie znaleziono zadania" in tool["description"]

    called = await client.post(
        f"/api/services/{svc['id']}/operations/get_task_manual/call",
        json={"args": {"id": "42"}},
    )
    assert called.status_code == 200 and called.json()["body"]["title"] == "A"


async def test_mock_returns_example_without_network_or_credential(client, remote):
    credential = await _credential(client)
    svc = (
        await client.post(
            "/api/services",
            json={"name": "Mock API", "base_url": "https://tasks.example.com/api"},
        )
    ).json()
    operation = {
        "title": "Pobierz zadanie",
        "path": "/tasks/{id}",
        "params": [{"name": "id", "location": "path", "required": True}],
        "response_example": {"id": "42", "title": "Z mocka"},
    }
    await client.post(
        f"/api/services/{svc['id']}/operations", json={"name": "get_task", "operation": operation}
    )
    await client.post(
        f"/api/services/{svc['id']}/operations",
        json={"name": "no_example", "operation": {"title": "Bez przykładu", "path": "/x"}},
    )
    settings = {**svc["settings"], "mock": True}
    # poświadczenie nadal wskazane, ale w trybie MOCK pomijane (brak 401 mimo złego tokenu)
    settings["environments"]["test"]["credential_id"] = credential
    patched = await client.patch(f"/api/services/{svc['id']}", json={"settings": settings})
    assert patched.status_code == 200 and patched.json()["settings"]["mock"] is True

    seen_before = len(remote)
    called = await client.post(
        f"/api/services/{svc['id']}/operations/get_task/call", json={"args": {"id": "7"}}
    )
    assert called.status_code == 200, called.text
    assert called.json()["body"] == {"id": "42", "title": "Z mocka"} and called.json()["ok"]
    assert len(remote) == seen_before  # żadnego żądania do usługi

    missing_arg = await client.post(
        f"/api/services/{svc['id']}/operations/get_task/call", json={"args": {}}
    )
    assert missing_arg.status_code == 422
    no_example = await client.post(
        f"/api/services/{svc['id']}/operations/no_example/call", json={"args": {}}
    )
    assert no_example.status_code == 409
    test = (await client.post(f"/api/services/{svc['id']}/test")).json()
    assert test["ok"] and "MOCK" in test["message"] and len(remote) == seen_before

    settings["mock"] = False
    await client.patch(f"/api/services/{svc['id']}", json={"settings": settings})
    real = await client.post(
        f"/api/services/{svc['id']}/operations/get_task/call", json={"args": {"id": "7"}}
    )
    assert real.json()["body"]["title"] == "A"


async def test_update_flags_and_credential_in_use_blocks_delete(client, remote):
    cred = await _credential(client)
    svc = await _create(client, credential_id=cred)
    r = await client.patch(
        f"/api/services/{svc['id']}",
        json={
            "name": "Zadania firmowe",
            "operations": {"create_task": {"enabled": False, "read_only": True}},
        },
    )
    ops = {o["name"]: o for o in r.json()["operations"]}
    assert r.json()["name"] == "Zadania firmowe" and ops["create_task"] == {
        **ops["create_task"],
        "enabled": False,
        "read_only": True,
    }
    r = await client.delete(f"/api/credentials/{cred}")
    assert r.status_code == 409 and "Zadania firmowe" in r.json()["error"]["message"]
    r = await client.patch(f"/api/services/{svc['id']}", json={"credential_id": None})
    assert r.json()["credential_id"] is None
    assert (await client.delete(f"/api/credentials/{cred}")).status_code == 204
    assert (await client.delete(f"/api/services/{svc['id']}")).status_code == 204


async def test_base_url_must_be_absolute_http(client, remote):
    r = await client.post(
        "/api/services", json={"source": {"text": json.dumps(SPEC)}, "base_url": "ftp://x"}
    )
    assert r.status_code == 422 and r.json()["error"]["issues"][0]["path"] == "base_url"


async def test_templates_create_working_service_with_csv_and_fixed_params(client):
    listing = (await client.get("/api/services/templates")).json()["items"]
    assert {t["id"] for t in listing} >= {"open-meteo", "restful-api"}
    r = await client.post("/api/services/templates/open-meteo", json={})
    assert r.status_code == 201, r.text
    svc = r.json()
    assert svc["settings"]["environments"]["production"]["base_url"].startswith(
        "https://customer-api"
    )
    ops = {o["name"]: o for o in svc["operations"]}
    dwd = ops["dwd_icon_forecast"]
    assert "models" not in dwd["input_schema"]["properties"]  # stała ukryta przed agentem
    assert dwd["input_schema"]["required"] == ["latitude", "longitude"]
    again = await client.post("/api/services/templates/open-meteo", json={})
    assert again.status_code == 409  # nazwa zajęta


def test_request_builder_joins_lists_applies_fixed_and_checks_values():
    from modules.services.client import build_request
    from modules.services.errors import ServiceCallError
    from modules.services.spec import OperationDef
    from modules.services.templates import TEMPLATES

    op = OperationDef.model_validate(TEMPLATES["open-meteo"]["operations"]["dwd_icon_forecast"])
    _, url, _, query, _ = build_request(
        "https://api.open-meteo.com",
        op,
        {"latitude": 52.52, "longitude": 13.41, "hourly": ["temperature_2m", "wind_speed_10m"]},
    )
    assert url == "https://api.open-meteo.com/v1/forecast"
    assert query["hourly"] == "temperature_2m,wind_speed_10m"
    assert query["models"] == "dwd_icon_seamless"
    for bad in (
        {"forecast_days": 99},
        {"hourly": ["nie_ma"]},
        {"temperature_unit": "kelvin"},
        {"models": "x"},
    ):
        with pytest.raises(ServiceCallError):
            build_request("https://api.open-meteo.com", op, {"latitude": 1, "longitude": 2, **bad})

    objects = OperationDef.model_validate(TEMPLATES["restful-api"]["operations"]["list_objects"])
    _, _, _, query, _ = build_request(
        "https://api.restful-api.dev",
        objects,
        {"collectionName": "products", "id": ["3", "5"]},
    )
    assert query["id"] == ["3", "5"]  # powtórzenia: id=3&id=5


async def test_service_headers_are_sent_kept_and_checked_and_head_returns_headers(client, remote):
    svc = await _create(client, name="Nagłówki", credential_id=await _credential(client))
    settings = {**svc["settings"], "headers": {"X-Api-Version": "2"}}
    saved = await client.patch(f"/api/services/{svc['id']}", json={"settings": settings})
    assert saved.status_code == 200, saved.text

    # zapis bez pola headers niczego nie gubi
    without = {k: v for k, v in saved.json()["settings"].items() if k != "headers"}
    kept = await client.patch(f"/api/services/{svc['id']}", json={"settings": without})
    assert kept.json()["settings"]["headers"] == {"X-Api-Version": "2"}

    bad = await client.patch(
        f"/api/services/{svc['id']}",
        json={"settings": {**settings, "headers": {"Authorization": "x"}}},
    )
    assert bad.status_code == 422
    assert bad.json()["error"]["issues"][0]["path"] == "settings.headers"

    added = await client.post(
        f"/api/services/{svc['id']}/operations",
        json={
            "name": "head_task",
            "operation": {
                "method": "HEAD",
                "path": "/tasks/1",
                "read_only": True,
                "headers": {"X-Trace": "tak"},
            },
        },
    )
    assert added.status_code == 201, added.text
    called = await client.post(f"/api/services/{svc['id']}/operations/head_task/call", json={})
    assert called.status_code == 200, called.text
    assert called.json()["body"]["content-type"] == "application/json"
    sent = remote[-1]
    assert (sent.method, sent.headers["x-api-version"], sent.headers["x-trace"]) == (
        "HEAD",
        "2",
        "tak",
    )


async def test_call_goes_to_the_chosen_environment_only_when_it_is_active(client, remote):
    svc = await _create(client, name="Środowiska", credential_id=await _credential(client))
    settings = svc["settings"]
    assert settings["environments"]["test"]["enabled"] is True
    assert settings["environments"]["production"]["enabled"] is False
    settings["environments"]["integration"] = {
        "base_url": "https://int.example.com/api",
        "credential_id": svc["credential_id"],
    }
    saved = await client.patch(f"/api/services/{svc['id']}", json={"settings": settings})
    assert saved.status_code == 200, saved.text
    assert saved.json()["settings"]["environments"]["integration"]["enabled"] is True

    url = f"/api/services/{svc['id']}/operations/get_task/call"
    sent = await client.post(url, json={"args": {"id": "1"}, "environment": "integration"})
    assert sent.status_code == 200, sent.text
    assert remote[-1].url.host == "int.example.com"
    await client.post(url, json={"args": {"id": "1"}})
    assert remote[-1].url.host == "tasks.example.com"

    off = saved.json()["settings"]
    off["environments"]["integration"]["enabled"] = False
    await client.patch(f"/api/services/{svc['id']}", json={"settings": off})
    refused = await client.post(url, json={"args": {"id": "1"}, "environment": "integration"})
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "service.environment_disabled"

    # zapis bez znacznika nie włącza środowiska z powrotem
    off["environments"]["integration"].pop("enabled")
    kept = await client.patch(f"/api/services/{svc['id']}", json={"settings": off})
    assert kept.json()["settings"]["environments"]["integration"]["enabled"] is False

    off["environments"]["test"]["enabled"] = False
    default_off = await client.patch(f"/api/services/{svc['id']}", json={"settings": off})
    assert default_off.status_code == 422


async def test_connection_check_uses_the_named_environment(client, remote):
    svc = await _create(client, name="Sprawdzanie", credential_id=await _credential(client))
    settings = svc["settings"]
    settings["environments"]["production"] = {
        "base_url": "https://prod.example.com/api",
        "credential_id": None,
        "enabled": False,
    }
    await client.patch(f"/api/services/{svc['id']}", json={"settings": settings})
    url = f"/api/services/{svc['id']}/test"
    checked = await client.post(f"{url}?environment=production")
    assert checked.status_code == 200, checked.text
    assert remote[-1].url.host == "prod.example.com"
    empty = await client.post(f"{url}?environment=integration")
    assert empty.json() == {
        "ok": False,
        "message": "To środowisko nie ma adresu.",
        "status": None,
        "latency_ms": None,
    }
