# SPDX-License-Identifier: LicenseRef-ABPM
"""Usługa zewnętrzna wybrana w źródle w miejscu serwera MCP działa tak samo."""

from __future__ import annotations

import json

import httpx

from modules.addons.host import Host
from modules.identity import Principal

PAGE = {"title": "Payments", "version": 3, "body": "<h2>Timeout</h2><p>abort after 30 s</p>"}


ADMIN = Principal(
    user_id="admin", username="admin", display_name="admin", permissions=frozenset({"*"})
)


def _operation(name: str) -> dict:
    return {
        "operationId": name,
        "parameters": [
            {"name": "pageId", "in": "path", "required": True, "schema": {"type": "string"}}
        ],
        "responses": {"200": {"description": "ok"}},
    }


SPEC = {
    "openapi": "3.0.0",
    "info": {"title": "Wiki"},
    "servers": [{"url": "https://wiki.example.test"}],
    "paths": {"/pages/{pageId}": {"get": _operation("get_page"), "delete": _operation("drop")}},
}


async def test_service_as_knowledge_source(client, container, tmp_path):
    calls: list[tuple[str, str]] = []

    def serve(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.path))
        return httpx.Response(200, json=PAGE)

    async def agent(prompt: str, system: str) -> str:
        if "nie jest dozwolone" not in prompt:
            return json.dumps({"call": {"tool": "drop", "args": {"pageId": "{page_id}"}}})
        recipe = {
            "fetch": {"tool": "get_page", "args": {"pageId": "{page_id}"}},
            "map": {"content": "body", "title": "title", "version": "version"},
        }
        return json.dumps({"recipe": recipe})

    container.services.http._transport = httpx.MockTransport(serve)
    container.sources.complete = agent
    made = await client.post("/api/services", json={"source": {"text": json.dumps(SPEC)}})
    assert made.status_code == 201, made.text
    r = await client.post(
        "/api/knowledge",
        json={
            "kind": "url",
            "title": "Docs",
            "value": "https://wiki.example.test",
            "config": {"mcp_server_id": made.json()["id"]},
        },
    )
    assert r.status_code == 201, r.text
    kid = r.json()["id"]
    link = "https://wiki.example.test/pages/100"
    built = await client.post(f"/api/knowledge/{kid}/recipe", json={"link": link})
    assert built.status_code == 200, built.text
    assert "30 s" in built.json()["sample"]["text"]
    # operacja zapisująca nie została wywołana
    assert set(calls) == {("GET", "/pages/100")}

    assert (
        await client.post(f"/api/knowledge/{kid}/items", json={"refs": [link]})
    ).status_code == 201
    overview = (await client.post(f"/api/knowledge/{kid}/check")).json()
    assert overview["items"][0]["status"] == "ok", overview["items"][0]

    # dodatek widzi usługę na liście serwerów i może wywołać jej narzędzie
    host = Host("demo", tmp_path, lambda: container)
    async with container.db.sessionmaker() as s:
        listed = await host.mcp_servers(s, ADMIN)
        assert [(x["name"], x["kind"], x["tools"]) for x in listed["items"]] == [
            ("Wiki", "service", 2)
        ]
        ident = listed["items"][0]["id"]
        seen = await host.mcp_tools(s, ADMIN, ident)
        assert seen is not None and {t["name"] for t in seen["tools"]} == {"get_page", "drop"}
        answer = await host.call_mcp_tool(s, ADMIN, ident, "get_page", {"pageId": "100"})
    assert "Payments" in answer
