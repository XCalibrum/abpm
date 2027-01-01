# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzia systemów z dodatków i obiektów zewnętrznych (na próbnym łączniku SQLite)."""

from __future__ import annotations

import json

from modules import identity, mcp_gateway
from modules.builder.tests.test_builder_services import _admin, rpc
from modules.objects.tests.test_external_objects import shop  # noqa: F401

TOOLS = [
    "builder_list_connectors",
    "builder_list_tables",
    "builder_check_query",
    "builder_create_service",
    "builder_add_operation",
    "builder_test_service",
    "builder_preview_external",
    "builder_create_object",
    "builder_set_object_source",
    "builder_set_catalog_command",
]


async def _headers(container, user_id):
    async with container.db.sessionmaker() as s:
        token = await mcp_gateway.issue(
            s, tools=[], builtins=TOOLS, run_id="run-c", agent_id="agent-c", user_id=user_id
        )
        await s.commit()
    return {"Authorization": f"Bearer {token}"}


async def _call(client, h, tool, **arguments):
    r = (await client.post("/api/mcp", json=rpc(tool, **arguments), headers=h)).json()["result"]
    text = r["content"][0]["text"]
    return r["isError"], text if r["isError"] else json.loads(text)


async def test_agent_builds_service_and_saved_query(client, container, shop):  # noqa: F811
    h = await _headers(container, await _admin(container, client))
    err, systems = await _call(client, h, "builder_list_connectors")
    assert not err and [i["id"] for i in systems["items"]] == ["demo.sample"]
    assert systems["items"][0]["auth_kinds"] == ["basic"]
    err, svc = await _call(
        client,
        h,
        "builder_create_service",
        name="Magazyn",
        connector={"id": "demo.sample", "options": {"host": "db.example.com"}},
    )
    assert not err, svc
    err, tables = await _call(client, h, "builder_list_tables", service_id=svc["id"], q="ord")
    assert not err and [i["name"] for i in tables["items"]] == ["orders"]
    err, table = await _call(client, h, "builder_list_tables", service_id=svc["id"], name="orders")
    assert not err and table["key"] == ["id"]

    text = "SELECT id, city FROM orders WHERE city = :city"
    err, found = await _call(client, h, "builder_check_query", service_id=svc["id"], text=text)
    assert not err and found["params"] == ["city"] and "rows" not in found
    err, found = await _call(
        client,
        h,
        "builder_check_query",
        service_id=svc["id"],
        text=text,
        run=True,
        params={"city": "Gdynia"},
    )
    assert not err and json.loads(found["rows"]) == [{"id": 2, "city": "Gdynia"}]
    err, problem = await _call(
        client, h, "builder_check_query", service_id=svc["id"], text="DELETE FROM orders", run=True
    )
    assert err and "czytają" in problem
    assert shop.db.execute("SELECT count(*) FROM orders").fetchone()[0] == 3

    err, out = await _call(
        client,
        h,
        "builder_add_operation",
        service_id=svc["id"],
        name="zamowienia_miasta",
        operation={"protocol": "query", "read_only": True, "query": {"text": text}},
    )
    assert not err, out
    err, out = await _call(
        client,
        h,
        "builder_test_service",
        service_id=svc["id"],
        operation="zamowienia_miasta",
        args={"city": "Gdynia"},
    )
    assert not err and "Gdynia" in out["body"]


async def test_agent_builds_external_object(client, container, shop):  # noqa: F811
    h = await _headers(container, await _admin(container, client))
    source = {"service_id": shop.service_id, "resource": "orders"}
    err, seen = await _call(client, h, "builder_preview_external", external=source)
    assert not err and seen["key"] == ["id"]
    external = {**source, "key": seen["key"]}
    err, obj = await _call(
        client,
        h,
        "builder_create_object",
        spec={"name": "Zamówienia", "fields": seen["fields"], "external": external},
    )
    assert not err, obj
    err, out = await _call(
        client,
        h,
        "builder_set_object_source",
        id=obj["id"],
        external={**external, "allow_update": True},
    )
    assert not err and out["external"]["allow_update"] is True
    err, out = await _call(
        client,
        h,
        "builder_set_object_source",
        id=obj["id"],
        external={**external, "key": ["nie_ma"]},
    )
    assert err and "nie_ma" in out


async def test_queries_need_edit_right(client, container, shop):  # noqa: F811
    await _admin(container, client)
    async with container.db.sessionmaker() as s:
        other = identity.User(username="obcy", display_name="Osoba Obca")
        s.add(other)
        await s.flush()
        uid = other.id
        await s.commit()
    h = await _headers(container, uid)
    for tool, args in (
        ("builder_list_tables", {}),
        ("builder_check_query", {"text": "SELECT 1", "run": True}),
    ):
        err, _ = await _call(client, h, tool, service_id=shop.service_id, **args)
        assert err


async def test_agent_changes_catalog_command(client, container, shop):  # noqa: F811
    h = await _headers(container, await _admin(container, client))
    err, systems = await _call(client, h, "builder_list_connectors")
    assert not err and systems["items"][0]["catalog"][0]["key"] == "tables"
    args = {"connector_id": "demo.sample", "name": "tables"}
    err, text = await _call(client, h, "builder_set_catalog_command", **args, text="DROP TABLE x")
    assert err and "tylko czytać" in text
    own = "SELECT name FROM sqlite_master"
    err, found = await _call(client, h, "builder_set_catalog_command", **args, text=own)
    assert not err and found["commands"]["resources"] == [own]
    items = (await client.get("/api/settings")).json()["items"]
    found = next(i for i in items if i["key"] == "services.catalog_commands")
    assert found["value"] == {"demo.sample/tables": own}
