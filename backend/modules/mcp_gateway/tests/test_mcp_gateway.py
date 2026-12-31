# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import json
import sys
from datetime import timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from app.core.outbound import HttpFactory
from modules.audit import AuditLog
from modules.mcp_gateway import BuiltinTool, McpServer, ToolRef, client_config, issue, revoke_run

SPEC = {
    "openapi": "3.0.0",
    "info": {"title": "CRM Główny"},
    "servers": [{"url": "https://crm.example.com"}],
    "paths": {
        "/clients/{id}": {
            "get": {
                "operationId": "getClient",
                "summary": "Klient",
                "parameters": [
                    {"name": "id", "in": "path", "required": True, "schema": {"type": "string"}}
                ],
            },
            "delete": {
                "operationId": "deleteClient",
                "parameters": [{"name": "id", "in": "path", "required": True}],
            },
        }
    },
}
FAKE = Path(__file__).with_name("fake_stdio_server.py")


@pytest.fixture
def remote(container):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.host == "mcp.example.com":
            body = json.loads(request.content)
            if "id" not in body:
                return httpx.Response(202)
            if body["method"] == "initialize":
                return httpx.Response(
                    200,
                    json={"jsonrpc": "2.0", "id": body["id"], "result": {}},
                    headers={"mcp-session-id": "s-1"},
                )
            assert request.headers["mcp-session-id"] == "s-1"
            tools = [{"name": "search", "description": "Szukaj", "inputSchema": {"type": "object"}}]
            return httpx.Response(
                200,
                text=f"data: {json.dumps({'jsonrpc': '2.0', 'id': body['id'], 'result': {'tools': tools}})}\n\n",
                headers={"content-type": "text/event-stream"},
            )
        if request.url.path.startswith("/clients/"):
            cid = request.url.path.rsplit("/", 1)[-1]
            return httpx.Response(
                404 if cid == "missing" else 200, json={"id": cid, "name": "ACME"}
            )
        return httpx.Response(404)

    container.services.http = HttpFactory(transport=httpx.MockTransport(handler))
    return seen


async def _service(client, disabled=()):
    r = await client.post(
        "/api/services", json={"source": {"text": json.dumps(SPEC)}, "disabled": list(disabled)}
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _grant(container, tools, builtins=(), ttl=timedelta(hours=1)):
    async with container.db.sessionmaker() as s:
        token = await issue(
            s, tools=tools, builtins=list(builtins), run_id="run-1", agent_id="agent-1", ttl=ttl
        )
        await s.commit()
    return {"Authorization": f"Bearer {token}"}


def rpc(method, params=None, rid=1):
    msg = {"jsonrpc": "2.0", "method": method, "params": params or {}}
    if rid is not None:
        msg["id"] = rid
    return msg


async def test_catalog_lists_enabled_operations_with_stable_names(client, remote):
    await _service(client, disabled=["delete_client"])
    body = (await client.get("/api/mcp/tools")).json()
    assert [t["name"] for t in body["items"]] == ["crm_glowny__get_client"]
    tool = body["items"][0]
    assert (
        tool["read_only"]
        and tool["service_name"] == "CRM Główny"
        and tool["input_schema"]["required"] == ["id"]
    )
    assert body["server_url"].endswith("/api/mcp")


async def test_endpoint_requires_valid_grant(client, container, remote):
    assert (await client.post("/api/mcp", json=rpc("ping"))).status_code == 401
    assert (
        await client.post("/api/mcp", json=rpc("ping"), headers={"Authorization": "Bearer nope"})
    ).status_code == 401
    expired = await _grant(container, [], ttl=timedelta(seconds=-1))
    assert (await client.post("/api/mcp", json=rpc("ping"), headers=expired)).status_code == 401
    h = await _grant(container, [])
    assert (await client.post("/api/mcp", json=rpc("ping"), headers=h)).json()["result"] == {}
    async with container.db.sessionmaker() as s:
        assert await revoke_run(s, "run-1") >= 1
        await s.commit()
    assert (await client.post("/api/mcp", json=rpc("ping"), headers=h)).status_code == 401
    assert (await client.get("/api/mcp")).status_code == 405


async def test_initialize_negotiates_version_and_notifications_get_202(client, container, remote):
    h = await _grant(container, [])
    r = (
        await client.post(
            "/api/mcp", json=rpc("initialize", {"protocolVersion": "2025-06-18"}), headers=h
        )
    ).json()
    assert (
        r["result"]["protocolVersion"] == "2025-06-18"
        and r["result"]["serverInfo"]["name"] == "abpm"
    )
    r = (
        await client.post(
            "/api/mcp", json=rpc("initialize", {"protocolVersion": "1999-01-01"}), headers=h
        )
    ).json()
    assert r["result"]["protocolVersion"] == "2025-06-18"
    assert (
        await client.post("/api/mcp", json=rpc("notifications/initialized", rid=None), headers=h)
    ).status_code == 202
    assert (await client.post("/api/mcp", json=[rpc("ping")], headers=h)).status_code == 400
    r = (await client.post("/api/mcp", json=rpc("resources/list"), headers=h)).json()
    assert r["error"]["code"] == -32601


async def test_agent_sees_and_calls_only_granted_tools_with_audit(client, container, remote):
    svc = await _service(client)
    h = await _grant(container, [ToolRef(svc["id"], "get_client")])
    tools = (await client.post("/api/mcp", json=rpc("tools/list"), headers=h)).json()["result"][
        "tools"
    ]
    assert [t["name"] for t in tools] == ["crm_glowny__get_client"]
    assert tools[0]["annotations"]["readOnlyHint"] is True and tools[0]["description"].startswith(
        "[CRM Główny]"
    )

    r = (
        await client.post(
            "/api/mcp",
            json=rpc("tools/call", {"name": "crm_glowny__get_client", "arguments": {"id": "7"}}),
            headers=h,
        )
    ).json()
    result = r["result"]
    assert result["isError"] is False and json.loads(result["content"][0]["text"]) == {
        "status": 200,
        "data": {"id": "7", "name": "ACME"},
    }

    r = (
        await client.post(
            "/api/mcp",
            json=rpc("tools/call", {"name": "crm_glowny__delete_client", "arguments": {"id": "7"}}),
            headers=h,
        )
    ).json()
    assert r["error"]["code"] == -32602  # nie ma w przepustce
    r = (
        await client.post(
            "/api/mcp",
            json=rpc("tools/call", {"name": "crm_glowny__get_client", "arguments": {}}),
            headers=h,
        )
    ).json()
    assert r["error"]["message"] == "Brak wymaganego argumentu „id”."
    r = (
        await client.post(
            "/api/mcp",
            json=rpc(
                "tools/call", {"name": "crm_glowny__get_client", "arguments": {"id": "missing"}}
            ),
            headers=h,
        )
    ).json()
    assert r["result"]["isError"] is True and '"status": 404' in r["result"]["content"][0]["text"]

    async with container.db.sessionmaker() as s:
        calls = list(await s.scalars(select(AuditLog).where(AuditLog.action == "service.call")))
    assert {(c.actor_type, c.actor_id, c.run_id) for c in calls} == {("agent", "agent-1", "run-1")}


async def test_builtin_tools_only_with_grant(client, container, remote):
    async def echo(grant, args):
        return {"run": grant.run_id, "q": args["q"]}

    container.mcp_builtins["memory_search"] = BuiltinTool(
        "memory_search",
        "Szukaj w pamięci",
        {"type": "object", "properties": {"q": {"type": "string"}}, "required": ["q"]},
        echo,
    )
    without = await _grant(container, [])
    names = [
        t["name"]
        for t in (await client.post("/api/mcp", json=rpc("tools/list"), headers=without)).json()[
            "result"
        ]["tools"]
    ]
    assert names == []
    h = await _grant(container, [], builtins=["memory_search"])
    r = (
        await client.post(
            "/api/mcp",
            json=rpc("tools/call", {"name": "memory_search", "arguments": {"q": "x"}}),
            headers=h,
        )
    ).json()
    assert json.loads(r["result"]["content"][0]["text"]) == {"run": "run-1", "q": "x"}


async def test_http_mcp_server_discovery_with_session_and_sse(client, remote):
    r = await client.post(
        "/api/mcp/servers",
        json={"name": "Wyszukiwarka", "transport": "http", "url": "https://mcp.example.com/mcp"},
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["last_error"] is None and [t["name"] for t in body["tools"]] == ["search"]


async def test_stdio_server_discovery_runs_process_with_sealed_env(client, container):
    r = await client.post(
        "/api/mcp/servers",
        json={
            "name": "Przeglądarka",
            "transport": "stdio",
            "command": sys.executable,
            "args": [str(FAKE)],
            "env": {"FAKE_TOKEN": "sekret-42"},
        },
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["last_error"] is None, body["last_error"]
    assert [(t["name"], t["read_only"]) for t in body["tools"]] == [
        ("browser_navigate", False),
        ("browser_snapshot", True),
    ]
    assert body["env_names"] == ["FAKE_TOKEN"] and "sekret-42" not in json.dumps(body["env_names"])
    async with container.db.sessionmaker() as s:
        row = await s.get(McpServer, body["id"])
        assert "sekret-42" not in json.dumps(row.env_sealed)
        cfg = await client_config(row, gateway=container.services)
    assert cfg == {
        "type": "stdio",
        "command": sys.executable,
        "args": [str(FAKE)],
        "env": {"FAKE_TOKEN": "sekret-42"},
    }
    listing = (await client.get("/api/mcp/servers")).text
    assert "sekret-42" not in listing.replace(body["tools"][0]["description"], "")


async def test_failed_discovery_is_saved_with_human_error(client):
    r = await client.post(
        "/api/mcp/servers",
        json={"name": "Zepsuty", "transport": "stdio", "command": "nie-ma-takiego-polecenia-abpm"},
    )
    assert r.status_code == 201 and "Nie udało się uruchomić serwera MCP" in r.json()["last_error"]
    r = await client.post("/api/mcp/servers", json={"name": "Zły", "transport": "ftp"})
    assert r.status_code == 422
    r = await client.post(
        "/api/mcp/servers", json={"name": "Zepsuty", "transport": "stdio", "command": "x"}
    )
    assert r.status_code == 409


async def test_http_server_credential_becomes_header_and_blocks_delete(client, container, remote):
    cred = (
        await client.post(
            "/api/credentials",
            json={"name": "MCP token", "kind": "bearer", "secret": {"token": "t-9"}},
        )
    ).json()["id"]
    srv = (
        await client.post(
            "/api/mcp/servers",
            json={
                "name": "Z tokenem",
                "transport": "http",
                "url": "https://mcp.example.com/mcp",
                "credential_id": cred,
            },
        )
    ).json()
    assert remote[0].headers["authorization"] == "Bearer t-9"
    async with container.db.sessionmaker() as s:
        cfg = await client_config(await s.get(McpServer, srv["id"]), gateway=container.services)
    assert cfg == {
        "type": "http",
        "url": "https://mcp.example.com/mcp",
        "headers": {"Authorization": "Bearer t-9"},
    }
    r = await client.delete(f"/api/credentials/{cred}")
    assert r.status_code == 409 and "Z tokenem" in r.json()["error"]["message"]
    assert (await client.delete(f"/api/mcp/servers/{srv['id']}")).status_code == 204


async def test_server_update_assigns_credential_keeps_env_and_rediscovers(
    client, container, remote
):
    srv = (
        await client.post(
            "/api/mcp/servers",
            json={"name": "Bez tokenu", "transport": "http", "url": "https://mcp.example.com/mcp"},
        )
    ).json()
    assert "authorization" not in remote[-1].headers
    cred = (
        await client.post(
            "/api/credentials",
            json={"name": "Token MCP", "kind": "bearer", "secret": {"token": "t-7"}},
        )
    ).json()["id"]
    r = await client.put(
        f"/api/mcp/servers/{srv['id']}",
        json={
            "name": "Z tokenem",
            "transport": "http",
            "url": "https://mcp.example.com/mcp",
            "credential_id": cred,
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["credential_id"] == cred and r.json()["name"] == "Z tokenem"
    assert (
        remote[-1].headers["authorization"] == "Bearer t-7"
    )  # narzędzia wczytane ponownie z tokenem

    # stdio: zmiana bez `env` zostawia zapisane zmienne
    stdio = (
        await client.post(
            "/api/mcp/servers",
            json={
                "name": "Przeglądarka",
                "transport": "stdio",
                "command": sys.executable,
                "args": [str(FAKE)],
                "env": {"FAKE_TOKEN": "sekret-42"},
            },
        )
    ).json()
    body = {"name": "Przeglądarka 2", "transport": "stdio", "command": sys.executable}
    r = await client.put(f"/api/mcp/servers/{stdio['id']}", json={**body, "args": [str(FAKE)]})
    assert r.status_code == 200 and r.json()["env_names"] == ["FAKE_TOKEN"]
    # nowa zmienna obok zachowanej, potem sama zachowana (druga znika)
    kept = {**body, "args": [str(FAKE)], "env": {"DRUGA": "2"}, "env_keep": ["FAKE_TOKEN"]}
    r = await client.put(f"/api/mcp/servers/{stdio['id']}", json=kept)
    assert r.json()["env_names"] == ["DRUGA", "FAKE_TOKEN"], r.text
    only = {**body, "args": [str(FAKE)], "env": {}, "env_keep": ["FAKE_TOKEN"]}
    r = await client.put(f"/api/mcp/servers/{stdio['id']}", json=only)
    assert r.json()["env_names"] == ["FAKE_TOKEN"] and r.json()["last_error"] is None
    r = await client.put(f"/api/mcp/servers/{stdio['id']}", json={**body, "name": "Z tokenem"})
    assert r.status_code == 409


async def test_mcp_server_moves_between_folders(client, remote):
    srv = (
        await client.post(
            "/api/mcp/servers",
            json={"name": "W folderze", "transport": "http", "url": "https://mcp.example.com/mcp"},
        )
    ).json()
    folder = (await client.post("/api/folders", json={"scope": "mcp", "name": "Zewnętrzne"})).json()
    r = await client.patch(f"/api/mcp/servers/{srv['id']}/meta", json={"folder_id": folder["id"]})
    assert r.status_code == 200 and r.json()["folder_id"] == folder["id"]
    listed = (await client.get("/api/mcp/servers")).json()["items"]
    assert listed[0]["folder_id"] == folder["id"]
    assert (await client.delete(f"/api/folders/{folder['id']}")).status_code == 204
    after = (await client.get("/api/mcp/servers")).json()["items"]
    assert after[0]["folder_id"] is None


async def test_server_list_is_searchable_and_paged(client, remote):
    for name in ("Alfa", "Beta", "Gamma"):
        r = await client.post(
            "/api/mcp/servers",
            json={"name": name, "transport": "http", "url": "https://mcp.example.com/mcp"},
        )
        assert r.status_code == 201, r.text
    page = (await client.get("/api/mcp/servers", params={"limit": 2})).json()
    assert [x["name"] for x in page["items"]] == ["Alfa", "Beta"] and page["total"] == 3
    found = (await client.get("/api/mcp/servers", params={"q": "gam"})).json()
    assert [x["name"] for x in found["items"]] == ["Gamma"] and found["total"] == 1
    root = (await client.get("/api/mcp/servers", params={"folder_id": "root"})).json()
    assert root["total"] == 3


async def test_server_list_resolves_ids(client, remote):
    made = []
    for name in ("Jeden", "Dwa"):
        made.append(
            (
                await client.post(
                    "/api/mcp/servers",
                    json={"name": name, "transport": "http", "url": "https://mcp.example.com/mcp"},
                )
            ).json()["id"]
        )
    got = (await client.get("/api/mcp/servers", params={"ids": made[1]})).json()
    assert [x["name"] for x in got["items"]] == ["Dwa"]


async def test_tool_services_are_paged_and_filtered(client, remote):
    await _service(client)
    page = (await client.get("/api/mcp/tools/services", params={"limit": 5})).json()
    assert page["total"] >= 1 and page["items"][0]["tool_count"] >= 1
    sid = page["items"][0]["id"]
    one = (await client.get("/api/mcp/tools", params={"service_id": sid})).json()
    assert one["items"] and {t["service_id"] for t in one["items"]} == {sid}
    assert (await client.get("/api/mcp/tools/services", params={"q": "zzzz-brak"})).json()[
        "total"
    ] == 0
    assert (await client.get("/api/mcp/tools/services", params={"ids": sid})).json()["total"] == 1


async def test_grant_carries_initiator_user_id(container):
    from modules.mcp_gateway import verify

    async with container.db.sessionmaker() as s:
        with_user = await issue(s, tools=[], run_id="r", agent_id="a", user_id="u-1")
        without = await issue(s, tools=[], run_id="r", agent_id="a")
        await s.commit()
    async with container.db.sessionmaker() as s:
        assert (await verify(s, with_user)).user_id == "u-1"
        assert (await verify(s, without)).user_id is None


def test_auth_error_names_status_headers_and_challenge() -> None:
    from modules.mcp_gateway import external

    resp = httpx.Response(
        401, headers={"WWW-Authenticate": 'Bearer realm="X"'}, text="brak dostępu"
    )
    msg = external._auth_message(resp, {"X-Prefix": "tajne"}, "initialize")
    assert "kod 401" in msg and "initialize" in msg and "X-Prefix" in msg
    assert "tajne" not in msg and 'Bearer realm="X"' in msg and "brak dostępu" in msg
    assert "wybierz poświadczenie" in external._auth_message(resp, {}, "tools/list")
    assert "ważność" in external._auth_message(resp, {"Authorization": "Bearer t"}, "tools/list")


async def test_key_in_mcp_url_is_masked_and_kept_on_save(client, container, remote):
    """Klucz w parametrze adresu nie wraca do UI ani eksportu, a zapis zamaskowanego adresu go nie gubi."""
    from modules.mcp_gateway.models import McpServer

    url = "https://mcp.example.com/mcp?api_key=tajne-123&region=eu"
    made = await client.post(
        "/api/mcp/servers", json={"name": "Z kluczem", "transport": "http", "url": url}
    )
    assert made.status_code == 201, made.text
    shown = made.json()["url"]
    assert "tajne" not in shown and "region=eu" in shown
    saved = await client.put(
        f"/api/mcp/servers/{made.json()['id']}",
        json={"name": "Z kluczem 2", "transport": "http", "url": shown},
    )
    assert saved.status_code == 200, saved.text
    async with container.db.sessionmaker() as s:
        assert (await s.get(McpServer, made.json()["id"])).url == url


async def test_each_active_environment_gets_its_own_tool(client, container, remote):
    svc = await _service(client, disabled=["delete_client"])
    settings = svc["settings"]
    settings["environments"]["production"] = {
        "base_url": "https://prod.example.com",
        "credential_id": None,
        "enabled": True,
    }
    saved = await client.patch(f"/api/services/{svc['id']}", json={"settings": settings})
    assert saved.status_code == 200, saved.text

    items = (await client.get("/api/mcp/tools")).json()["items"]
    assert [(t["name"], t.get("environment"), t["service_name"]) for t in items] == [
        ("crm_glowny__get_client", None, "CRM Główny"),
        ("crm_glowny_test__get_client", "test", "CRM Główny · Testowe"),
        ("crm_glowny_prod__get_client", "production", "CRM Główny · Produkcyjne"),
    ]

    ref = ToolRef(svc["id"], "get_client", "production")
    headers = await _grant(container, [ref])
    listed = await client.post("/api/mcp", json=rpc("tools/list"), headers=headers)
    names = [t["name"] for t in listed.json()["result"]["tools"]]
    assert names == ["crm_glowny_prod__get_client"]
    await client.post(
        "/api/mcp",
        json=rpc("tools/call", {"name": names[0], "arguments": {"id": "7"}}),
        headers=headers,
    )
    assert remote[-1].url.host == "prod.example.com"
