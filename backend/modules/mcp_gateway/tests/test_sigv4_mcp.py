# SPDX-License-Identifier: LicenseRef-ABPM
"""Podpis SigV4 w bramie MCP: atrapa serwera liczy podpis z tego, co naprawdę dostała."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select

from app.core.outbound import HttpFactory
from modules.audit import AuditLog
from modules.mcp_gateway import McpServer, call_tool, client_config, issue, relay, revoke_run
from modules.services import ServiceCallError
from modules.services.sigv4 import sign

URL = "https://signed.example.com/mcp"
KEYS = {"access_key_id": "AKTEST", "secret_access_key": "bardzo-tajny-klucz"}
META = {"region": "eu-test-1", "service": "demo"}


def _signature_ok(request: httpx.Request) -> bool:
    stamp = datetime.strptime(request.headers["x-amz-date"], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
    expected = sign(
        method=request.method,
        url=request.url,
        headers={k: v for k, v in request.headers.items() if k in ("host", "content-type")}
        | {k: v for k, v in request.headers.items() if k.startswith("x-amz-meta-")},
        body=request.content,
        now=stamp,
        **KEYS,
        **META,
    )
    return request.headers["authorization"] == expected["Authorization"]


@pytest.fixture
def remote(container):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.host == "plain.example.com":
            assert "x-amz-date" not in request.headers
        elif not _signature_ok(request):
            return httpx.Response(403, text="zly podpis")
        if request.url.host == "rest.example.com":
            return httpx.Response(200, json={"ok": True})
        if request.method == "DELETE":
            return httpx.Response(204)
        body = json.loads(request.content)
        if "id" not in body:
            return httpx.Response(202)
        if body["method"] == "initialize":
            return httpx.Response(
                200,
                json={"jsonrpc": "2.0", "id": body["id"], "result": {}},
                headers={"mcp-session-id": "s-1"},
            )
        if body["method"] == "tools/list":
            tools = [{"name": "search", "inputSchema": {"type": "object"}}]
            result = {"tools": tools}
        else:
            result = {"content": [{"type": "text", "text": "wynik"}]}
        return httpx.Response(
            200,
            text=f"data: {json.dumps({'jsonrpc': '2.0', 'id': body['id'], 'result': result})}\n\n",
            headers={"content-type": "text/event-stream", "set-cookie": "a=1"},
        )

    container.services.http = HttpFactory(transport=httpx.MockTransport(handler))
    return seen


async def _credential(client, **extra) -> str:
    r = await client.post(
        "/api/credentials",
        json={"name": "Podpis", "kind": "sigv4", "secret": KEYS, "meta": META, **extra},
    )
    assert r.status_code == 201, r.text
    assert "bardzo-tajny" not in r.text
    return r.json()["id"]


async def _server(client, url=URL, credential=None, name="Podpisany") -> dict:
    r = await client.post(
        "/api/mcp/servers",
        json={"name": name, "transport": "http", "url": url, "credential_id": credential},
    )
    assert r.status_code == 201, r.text
    return r.json()


async def test_discovery_and_calls_are_signed_and_others_are_not(client, container, remote):
    cred = await _credential(client)
    srv = await _server(client, credential=cred)
    assert srv["last_error"] is None and [t["name"] for t in srv["tools"]] == ["search"]
    assert remote[-1].headers["mcp-session-id"] == "s-1"
    async with container.db.sessionmaker() as s:
        row = await s.get(McpServer, srv["id"])
    assert await call_tool(row, "search", {"q": "ą"}, gateway=container.services) == "wynik"

    # serwer bez poświadczenia i z tokenem: żadnych nagłówków podpisu
    plain = await _server(client, "https://plain.example.com/mcp", name="Zwykły")
    assert plain["last_error"] is None and "authorization" not in remote[-1].headers
    token = (
        await client.post(
            "/api/credentials",
            json={"name": "Token", "kind": "bearer", "secret": {"token": "t-1"}},
        )
    ).json()["id"]
    await _server(client, "https://plain.example.com/b", token, name="Z tokenem")
    assert remote[-1].headers["authorization"] == "Bearer t-1"
    assert not any(k.startswith("x-amz") for k in remote[-1].headers)


async def test_signed_credential_never_becomes_static_headers(client, container, remote):
    srv = await _server(client, credential=await _credential(client))
    async with container.db.sessionmaker() as s:
        row = await s.get(McpServer, srv["id"])
    with pytest.raises(ServiceCallError):
        await client_config(row, gateway=container.services)


async def test_rejected_signature_names_region_and_service(client, remote):
    cred = await _credential(client, meta={**META, "region": "zly-region"})
    srv = await _server(client, credential=cred)
    assert "zly-region" in srv["last_error"] and "demo" in srv["last_error"]
    assert "bardzo-tajny" not in srv["last_error"]


async def test_service_operation_is_signed(client, remote):
    spec = {
        "openapi": "3.0.0",
        "info": {"title": "Magazyn"},
        "servers": [{"url": "https://rest.example.com"}],
        "paths": {
            "/items/{id}": {
                "post": {
                    "operationId": "addItem",
                    "parameters": [
                        {"name": "id", "in": "path", "required": True},
                        {"name": "q", "in": "query"},
                    ],
                    "requestBody": {"content": {"application/json": {"schema": {}}}},
                }
            }
        },
    }
    cred = await _credential(client)
    r = await client.post(
        "/api/services", json={"source": {"text": json.dumps(spec)}, "credential_id": cred}
    )
    assert r.status_code == 201, r.text
    r = await client.post(
        f"/api/services/{r.json()['id']}/operations/add_item/call",
        json={"args": {"id": "a b", "q": "x y+z", "body": {"n": "ł"}}},
    )
    assert r.status_code == 200 and r.json()["status"] == 200, r.text


async def _relay_entry(client, container, tools=None, run="run-1"):
    srv = await _server(client, credential=await _credential(client))
    async with container.db.sessionmaker() as s:
        token = await issue(s, tools=[], run_id=run, agent_id="agent-1", ttl=timedelta(hours=1))
        await s.commit()
    entry = relay.config("http://test", token, srv["id"], tools)
    return srv, entry, token


def _rpc(method, rid=1, **params):
    return {"jsonrpc": "2.0", "id": rid, "method": method, "params": params}


async def test_relay_signs_without_leaking_keys_or_grant(client, container, remote):
    _, entry, token = await _relay_entry(client, container)
    assert entry["url"] == "http://test/api/mcp/relay"
    assert "AKTEST" not in json.dumps(entry) and "tajny" not in json.dumps(entry)
    h = entry["headers"]
    r = await client.post("/api/mcp/relay", json=_rpc("initialize"), headers=h)
    assert r.status_code == 200 and r.headers["mcp-session-id"] == "s-1"
    r = await client.post(
        "/api/mcp/relay",
        json=_rpc("tools/call", name="search", arguments={}),
        headers={**h, "Mcp-Session-Id": "s-1"},
    )
    assert r.status_code == 200 and "wynik" in r.text and "set-cookie" not in r.headers
    sent = remote[-1]
    assert sent.headers["mcp-session-id"] == "s-1" and token not in str(sent.headers)
    assert relay.SCOPE_HEADER not in sent.headers
    assert (await client.delete("/api/mcp/relay", headers=h)).status_code == 204
    assert (await client.get("/api/mcp/relay")).status_code == 405
    async with container.db.sessionmaker() as s:
        row = await s.scalar(select(AuditLog).where(AuditLog.action == "mcp_server.relay_call"))
        assert row is not None and row.run_id == "run-1"


async def test_relay_limits_agent_to_granted_server_and_tools(client, container, remote):
    srv, entry, _ = await _relay_entry(client, container, tools=["search"])
    h = entry["headers"]
    before = len(remote)
    for message in (
        _rpc("tools/call", name="delete_all"),
        _rpc("resources/read", uri="x"),
    ):
        r = await client.post("/api/mcp/relay", json=message, headers=h)
        assert r.json()["error"]["code"] == -32601
    assert len(remote) == before  # nic nie wyszło na zewnątrz
    r = await client.post("/api/mcp/relay", json=_rpc("tools/call", name="search"), headers=h)
    assert "wynik" in r.text

    # sama przepustka, podrobiony zakres i cudza przepustka nie wystarczą
    async with container.db.sessionmaker() as s:
        other = await issue(s, tools=[], run_id="run-2", agent_id="agent-2")
        await s.commit()
    for headers in (
        {"Authorization": h["Authorization"]},
        {**h, relay.SCOPE_HEADER: "v2:xx:AAAA"},
        {**h, "Authorization": f"Bearer {other}"},
    ):
        r = await client.post("/api/mcp/relay", json=_rpc("ping"), headers=headers)
        assert r.status_code == 401
    async with container.db.sessionmaker() as s:
        await revoke_run(s, "run-1")
        await s.commit()
    assert (await client.post("/api/mcp/relay", json=_rpc("ping"), headers=h)).status_code == 401
    assert srv["id"]


async def test_relay_stops_when_server_no_longer_uses_signing(client, container, remote):
    srv, entry, _ = await _relay_entry(client, container)
    r = await client.put(
        f"/api/mcp/servers/{srv['id']}",
        json={"name": "Podpisany", "transport": "http", "url": "https://plain.example.com/mcp"},
    )
    assert r.status_code == 200, r.text
    r = await client.post("/api/mcp/relay", json=_rpc("ping"), headers=entry["headers"])
    assert r.status_code == 404
