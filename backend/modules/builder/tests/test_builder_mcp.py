# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import json

import httpx
from sqlalchemy import select

from app.core.outbound import HttpFactory
from modules import identity, mcp_gateway
from modules.audit import AuditLog

TOOLS = ["builder_import_mcp_servers", "builder_export_mcp_servers", "builder_get_schema"]
HTTP_FILE = json.dumps(
    {"mcpServers": {"wiki": {"type": "sse", "url": "https://mcp.example.com/mcp"}}}
)
STDIO_FILE = json.dumps(
    {"mcpServers": {"fs": {"command": "npx", "args": ["-y", "pkg"], "env": {"K": "tajne-9"}}}}
)


def rpc(tool, **arguments):
    return {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": tool, "arguments": arguments},
    }


async def _headers(container, user_id):
    async with container.db.sessionmaker() as s:
        token = await mcp_gateway.issue(
            s, tools=[], builtins=TOOLS, run_id="run-mcp", agent_id="agent-mcp", user_id=user_id
        )
        await s.commit()
    return {"Authorization": f"Bearer {token}"}


async def _call(client, h, tool, **arguments):
    r = (await client.post("/api/mcp", json=rpc(tool, **arguments), headers=h)).json()["result"]
    return r["isError"], r["content"][0]["text"]


async def _admin(container, client):
    await client.get("/api/services")
    async with container.db.sessionmaker() as s:
        return (await identity.resolve_principal(s)).user_id


def _mock(container):
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if "id" not in body:
            return httpx.Response(202)
        result = {"tools": [{"name": "search"}]} if body["method"] == "tools/list" else {}
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": result})

    container.services.http = HttpFactory(transport=httpx.MockTransport(handler))


async def test_dry_run_then_http_import_with_audit_and_export(client, container):
    _mock(container)
    h = await _headers(container, await _admin(container, client))
    err, text = await _call(client, h, "builder_get_schema", kind="mcp")
    assert not err and "mcpServers" in text
    err, text = await _call(client, h, "builder_import_mcp_servers", text=HTTP_FILE)
    assert not err and "nastepny_krok" in text
    assert (await client.get("/api/mcp/servers")).json()["total"] == 0
    err, text = await _call(client, h, "builder_import_mcp_servers", text=HTTP_FILE, dry_run=False)
    assert not err, text
    body = json.loads(text)
    assert body["created"] == ["wiki"] and body["links"][0].startswith("/config/mcp/")
    servers = (await client.get("/api/mcp/servers")).json()["items"]
    assert [t["name"] for t in servers[0]["tools"]] == ["search"]
    async with container.db.sessionmaker() as s:
        actions = set(await s.scalars(select(AuditLog.action).where(AuditLog.run_id == "run-mcp")))
    assert "builder.mcp.import" in actions
    err, text = await _call(client, h, "builder_export_mcp_servers")
    assert (
        not err and json.loads(text)["mcpServers"]["wiki"]["url"] == "https://mcp.example.com/mcp"
    )


async def test_stdio_needs_human_and_permission_is_checked(client, container):
    h = await _headers(container, await _admin(container, client))
    err, text = await _call(client, h, "builder_import_mcp_servers", text=STDIO_FILE, dry_run=False)
    assert err and "/config/mcp/import" in text and "tajne-9" not in text
    assert (await client.get("/api/mcp/servers")).json()["total"] == 0

    async with container.db.sessionmaker() as s:
        executor = identity.User(username="wykonawca-mcp", display_name="W")
        s.add(executor)
        await s.flush()
        s.add(identity.UserRole(user_id=executor.id, role="executor"))
        await s.commit()
    h2 = await _headers(container, executor.id)
    for tool, args in [
        ("builder_import_mcp_servers", {"text": HTTP_FILE}),
        ("builder_export_mcp_servers", {}),
    ]:
        err, text = await _call(client, h2, tool, **args)
        assert err and "mcp.manage" in text, tool


async def test_create_list_update_http_server(client, container):
    _mock(container)
    h = await _headers(container, await _admin(container, client))
    h = {"Authorization": h["Authorization"]}
    async with container.db.sessionmaker() as s:
        token = await mcp_gateway.issue(
            s,
            tools=[],
            builtins=[
                "builder_list_mcp_servers",
                "builder_create_mcp_server",
                "builder_update_mcp_server",
            ],
            run_id="run-mcp2",
            agent_id="agent-mcp",
            user_id=await _admin(container, client),
        )
        await s.commit()
    h = {"Authorization": f"Bearer {token}"}
    err, text = await _call(
        client, h, "builder_create_mcp_server", name="wiki", url="https://mcp.example.com/mcp"
    )
    assert not err, text
    made = json.loads(text)
    assert made["tools"][0]["name"] == "search" and made["link"].startswith("/config/mcp/")
    err, text = await _call(client, h, "builder_list_mcp_servers")
    assert not err and json.loads(text)["items"][0]["name"] == "wiki"
    err, text = await _call(
        client,
        h,
        "builder_update_mcp_server",
        id=made["id"],
        name="wiki2",
        url="https://mcp.example.com/mcp",
    )
    assert not err and json.loads(text)["name"] == "wiki2"
    err, text = await _call(
        client, h, "builder_create_mcp_server", name="fs", url="x", transport="stdio"
    )
    assert err and "człowiek" in text
