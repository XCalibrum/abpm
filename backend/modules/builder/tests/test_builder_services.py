# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import json

import httpx
from sqlalchemy import select

from app.core.outbound import HttpFactory
from modules import identity, mcp_gateway
from modules.audit import AuditLog
from modules.builder.schemas import schema_for

TOOLS = [
    "builder_create_service",
    "builder_add_operation",
    "builder_update_operation",
    "builder_test_service",
    "builder_list_credentials",
]
OPENAPI = {
    "openapi": "3.0.0",
    "info": {"title": "NBP"},
    "servers": [{"url": "https://api.nbp.example/api"}],
    "paths": {
        "/rates/{table}": {
            "get": {
                "operationId": "getRates",
                "parameters": [{"name": "table", "in": "path", "required": True}],
            }
        }
    },
}
RATES = {
    "method": "GET",
    "path": "/rates/{table}",
    "params": [{"name": "table", "location": "path", "required": True}],
    "read_only": True,
}


def rpc(tool, **arguments):
    return {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": tool, "arguments": arguments},
    }


async def _headers(container, user_id, builtins=TOOLS):
    async with container.db.sessionmaker() as s:
        token = await mcp_gateway.issue(
            s, tools=[], builtins=builtins, run_id="run-b2", agent_id="agent-b2", user_id=user_id
        )
        await s.commit()
    return {"Authorization": f"Bearer {token}"}


async def _call(client, h, tool, **arguments):
    r = (await client.post("/api/mcp", json=rpc(tool, **arguments), headers=h)).json()["result"]
    return r["isError"], r["content"][0]["text"]


async def _admin(container, client):
    await client.get("/api/services")  # tworzy użytkownika-administratora
    async with container.db.sessionmaker() as s:
        return (await identity.resolve_principal(s)).user_id


async def test_create_from_openapi_and_manual_with_operations(client, container):
    h = await _headers(container, await _admin(container, client))
    err, text = await _call(client, h, "builder_create_service", openapi_text=json.dumps(OPENAPI))
    assert not err, text
    first = json.loads(text)
    assert first["operations"] == ["get_rates"]

    err, text = await _call(
        client,
        h,
        "builder_create_service",
        name="Ręczna",
        base_url="https://api.reczna.example",
        operations={"get_rates": RATES},
    )
    assert not err, text
    manual = json.loads(text)
    assert manual["operations"] == ["get_rates"]

    err, text = await _call(
        client,
        h,
        "builder_add_operation",
        service_id=manual["id"],
        name="get_one",
        operation={**RATES, "path": "/one/{table}"},
    )
    assert not err, text
    err, text = await _call(
        client,
        h,
        "builder_update_operation",
        service_id=manual["id"],
        name="get_one",
        operation={**RATES, "path": "/uno/{table}", "title": "Jeden"},
    )
    assert not err, text
    svc = (await client.get(f"/api/services/{manual['id']}")).json()
    assert {o["name"]: o["path"] for o in svc["operations"]}["get_one"] == "/uno/{table}"

    async with container.db.sessionmaker() as s:
        actions = {
            (a.action, a.actor_type, a.run_id)
            for a in await s.scalars(select(AuditLog).where(AuditLog.run_id == "run-b2"))
        }
    assert ("builder.service.create", "agent", "run-b2") in actions
    assert ("builder.service.operation_update", "agent", "run-b2") in actions


async def test_validation_errors_come_back_with_field_paths(client, container):
    h = await _headers(container, await _admin(container, client))
    err, text = await _call(
        client,
        h,
        "builder_create_service",
        name="Zła",
        base_url="https://x.example",
        operations={"op": {**RATES, "path": "/a/{brak}", "params": []}},
    )
    assert err
    assert "brak" in text
    # nic nie zostalo zapisane
    assert (await client.get("/api/services")).json()["items"] == []
    err, text = await _call(
        client,
        h,
        "builder_create_service",
        name="Zła2",
        base_url="https://x.example",
        operations={"op": {"methode": "GET"}},
    )
    assert err and "methode" in text


async def test_ssrf_unknown_credential_and_permissions(client, container):
    h = await _headers(container, await _admin(container, client))
    err, text = await _call(
        client, h, "builder_create_service", openapi_url="http://127.0.0.1:9/spec.json"
    )
    assert err
    err, text = await _call(
        client,
        h,
        "builder_create_service",
        name="Z",
        base_url="https://x.example",
        credential_id="nie-ma",
    )
    assert err and "Dostępne" in text

    async with container.db.sessionmaker() as s:
        executor = identity.User(username="wykonawca3", display_name="W")
        s.add(executor)
        await s.flush()
        s.add(identity.UserRole(user_id=executor.id, role="executor"))
        await s.commit()
    h2 = await _headers(container, executor.id)
    for name, args in [
        ("builder_create_service", {"name": "Z", "base_url": "https://x.example"}),
        ("builder_add_operation", {"service_id": "x", "name": "a", "operation": RATES}),
        ("builder_update_operation", {"service_id": "x", "name": "a", "operation": RATES}),
        ("builder_test_service", {"service_id": "x", "operation": "a"}),
    ]:
        err, text = await _call(client, h2, name, **args)
        assert err and "service.manage" in text, name


async def test_test_service_only_read_only_and_redacted(client, container):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"rate": 4.2, "token": "sk-live-SUPER-SECRET-123"})

    container.services.http = HttpFactory(transport=httpx.MockTransport(handler))
    h = await _headers(container, await _admin(container, client))
    err, text = await _call(
        client,
        h,
        "builder_create_service",
        name="Kursy",
        base_url="https://api.kursy.example",
        operations={"read": RATES, "write": {**RATES, "method": "POST", "read_only": False}},
    )
    svc = json.loads(text)["id"]
    err, text = await _call(
        client, h, "builder_test_service", service_id=svc, operation="read", args={"table": "A"}
    )
    assert not err, text
    assert "4.2" in text and "SUPER-SECRET" not in text
    err, text = await _call(client, h, "builder_test_service", service_id=svc, operation="write")
    assert err and "read_only" in text


async def test_effect_class_is_set_kept_and_described(client, container):
    h = await _headers(container, await _admin(container, client))
    err, text = await _call(
        client, h, "builder_create_service", name="Sklep", base_url="https://shop.example"
    )
    assert not err, text
    sid = json.loads(text)["id"]
    order = {"method": "POST", "path": "/orders", "effect_class": "reversible"}
    err, text = await _call(
        client, h, "builder_add_operation", service_id=sid, name="order", operation=order
    )
    assert not err and json.loads(text)["effect_class"] == "reversible", text

    async def update(**operation):
        return await _call(
            client,
            h,
            "builder_update_operation",
            service_id=sid,
            name="order",
            operation={"method": "POST", "path": "/v2/orders", **operation},
        )

    err, text = await update()  # pominięta klasa zostaje
    assert not err and json.loads(text)["effect_class"] == "reversible", text
    err, text = await update(effect_class="irreversible")
    assert not err and json.loads(text)["effect_class"] == "irreversible", text
    err, text = await update(effect_class="magiczny")
    assert err and "effect_class" in text
    [op] = (await client.get(f"/api/services/{sid}")).json()["operations"]
    assert (op["path"], op["effect_class"]) == ("/v2/orders", "irreversible")

    schema = schema_for("service_operation")
    assert "irreversible" in schema["schema"]["properties"]["effect_class"]["enum"]
    assert "effect_class" in schema["example"]["uwaga"]


async def test_waiting_room_is_set_kept_and_described(client, container):
    h = await _headers(container, await _admin(container, client))
    err, text = await _call(
        client, h, "builder_create_service", name="Bank", base_url="https://bank.example"
    )
    assert not err, text
    sid = json.loads(text)["id"]

    async def save(tool, **operation):
        body = {"method": "POST", "path": "/transfers", **operation}
        return await _call(client, h, tool, service_id=sid, name="transfer", operation=body)

    err, text = await save("builder_add_operation", hold_minutes=5)
    assert err and "irreversible" in text  # bez klasy „nieodwracalna” poczekalnia nie działa
    err, text = await save("builder_add_operation", effect_class="irreversible", hold_minutes=5)
    assert not err and json.loads(text)["hold_minutes"] == 5, text
    err, text = await save("builder_update_operation", title="Przelew")  # pominięte zostaje
    assert not err and json.loads(text)["hold_minutes"] == 5, text
    [op] = (await client.get(f"/api/services/{sid}")).json()["operations"]
    assert op["hold_minutes"] == 5  # formularz musi widzieć ustawienie, inaczej by je skasował
    err, text = await save("builder_update_operation", hold_minutes=1441)
    assert err and "hold_minutes" in text
    # poczekalnia chroni przed agentem: wydłużyć może, skrócić, wyłączyć ani obejść nie
    for change in ({"hold_minutes": 4}, {"hold_minutes": 0}, {"effect_class": "reversible"}):
        err, text = await save("builder_update_operation", **change)
        assert err and "poczekalni" in text, text
    deleting = await _headers(
        container, await _admin(container, client), ("builder_delete_operation",)
    )
    err, text = await _call(
        client, deleting, "builder_delete_operation", service_id=sid, name="transfer"
    )
    assert err and "poczekalni" in text, text
    err, text = await save("builder_update_operation", hold_minutes=9)
    assert not err and json.loads(text)["hold_minutes"] == 9, text
    schema = schema_for("service_operation")
    assert schema["schema"]["properties"]["hold_minutes"]["maximum"] == 1440
    assert "hold_minutes" in schema["example"]["uwaga"]
    process = schema_for("process")
    assert "skip_hold" in json.dumps(process["schema"])
    assert "skip_hold" in process["example"]["wywolanie_uslugi"]


async def test_fresh_seconds_is_set_kept_and_described(client, container):
    h = await _headers(container, await _admin(container, client))
    err, text = await _call(
        client, h, "builder_create_service", name="Kursy", base_url="https://rates.example"
    )
    assert not err, text
    sid = json.loads(text)["id"]

    async def save(tool, **operation):
        body = {"method": "GET", "path": "/rates", "read_only": True, **operation}
        return await _call(client, h, tool, service_id=sid, name="rates", operation=body)

    err, text = await save("builder_add_operation")
    assert not err and json.loads(text)["fresh_seconds"] == 0, text
    err, text = await save("builder_update_operation", fresh_seconds=60)
    assert not err and json.loads(text)["fresh_seconds"] == 60, text
    err, text = await save("builder_update_operation", title="Kursy")  # pominięte zostaje
    assert not err and json.loads(text)["fresh_seconds"] == 60, text
    err, text = await save("builder_update_operation", fresh_seconds=9999)
    assert err and "fresh_seconds" in text
    err, text = await save("builder_update_operation", fresh_seconds=0)
    assert not err and json.loads(text)["fresh_seconds"] == 0, text
    schema = schema_for("service_operation")
    assert schema["schema"]["properties"]["fresh_seconds"]["maximum"] == 3600
    assert "fresh_seconds" in schema["example"]["uwaga"]


async def test_service_with_outside_data_is_marked_at_creation(client, container):
    h = await _headers(container, await _admin(container, client))
    for name, given, expected in (
        ("Skrzynka", {"external_data": True}, True),
        ("Sklep", {}, False),
    ):
        err, text = await _call(
            client,
            h,
            "builder_create_service",
            name=name,
            base_url=f"https://{name.lower()}.example",
            **given,
        )
        assert not err, text
        made = json.loads(text)
        assert made["external_data"] is expected
        svc = (await client.get(f"/api/services/{made['id']}")).json()
        assert svc["settings"]["external_data"] is expected
