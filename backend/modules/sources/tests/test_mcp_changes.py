# SPDX-License-Identifier: LicenseRef-ABPM
"""Odświeżanie przez MCP: samo tylko z wykrywaniem zmian, inaczej na żądanie człowieka."""

from __future__ import annotations

import json
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select

from app.core.db import utcnow
from modules.sources import SourceItem

PAGES = {"1": "pierwsza", "2": "druga"}


class Wiki:
    def __init__(self) -> None:
        self.pages = dict(PAGES)
        self.versions = {"1": 1, "2": 1}
        self.changed: list[str] = []
        self.id_field = "id"
        self.calls: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if "id" not in body:
            return httpx.Response(202)
        if body["method"] == "initialize":
            result = {"protocolVersion": "2025-03-26", "capabilities": {}}
        elif body["method"] == "tools/list":
            names = ["read", "recent", "stat"]
            result = {"tools": [{"name": n, "annotations": {"readOnlyHint": True}} for n in names]}
        else:
            name, args = body["params"]["name"], body["params"]["arguments"]
            self.calls.append(f"{name}:{args.get('id', '')}")
            if name == "read":
                data = {"text": self.pages[args["id"]], "title": f"S{args['id']}"}
            elif name == "stat":
                data = {"version": self.versions[args["id"]]}
            else:
                assert args["since"].endswith("Z")
                data = {"items": [{self.id_field: i} for i in self.changed]}
            result = {"content": [{"type": "text", "text": json.dumps(data)}]}
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": result})


def recipe(detect: str | None) -> dict:
    parts: dict = {
        "fetch": {"tool": "read", "args": {"id": "{id}"}},
        "map": {"content": "text", "title": "title"},
    }
    if detect == "changes":
        parts["changes"] = {"tool": "recent", "args": {"since": "{since}"}, "items": "items"}
    if detect == "stat":
        parts["stat"] = {"tool": "stat", "args": {"id": "{id}"}, "version": "version"}
    return parts


async def _setup(client, container, detect: str | None) -> tuple[Wiki, str, list[str]]:
    wiki = Wiki()
    container.services.http._transport = httpx.MockTransport(wiki)

    async def agent(prompt: str, system: str) -> str:
        return json.dumps({"recipe": recipe(detect)})

    container.sources.complete = agent
    server = await client.post(
        "/api/mcp/servers",
        json={"name": "Wiki", "transport": "http", "url": "https://mcp.example.test/mcp"},
    )
    created = await client.post(
        "/api/knowledge",
        json={
            "kind": "url",
            "title": "Wiki",
            "value": "https://wiki.example.test/",
            "config": {"mcp_server_id": server.json()["id"]},
        },
    )
    kid = created.json()["id"]
    added = await client.post(f"/api/knowledge/{kid}/items", json={"refs": ["1", "2"]})
    assert added.status_code == 201, added.text
    await container.sources.tick()  # nowe pozycje pobierają się same w obu trybach
    return wiki, kid, [i["id"] for i in added.json()["items"]]


async def _later(container) -> None:
    """Przesuwa terminy w przeszłość i uruchamia pracę w tle."""
    async with container.db.sessionmaker() as s:
        for row in await s.scalars(select(SourceItem)):
            row.next_check_at = utcnow() - timedelta(minutes=1)
        await s.commit()
    await container.sources.tick()


async def _text(client, kid: str, query: str) -> bool:
    r = await client.post(f"/api/knowledge/{kid}/search", json={"query": query})
    return bool(r.json()["items"])


async def test_without_change_detection_only_a_person_refreshes(client, container):
    wiki, kid, items = await _setup(client, container, None)
    assert (await client.get(f"/api/knowledge/{kid}/index")).json()["automatic"] is False
    wiki.pages = {"1": "zmieniona", "2": "poprawiona"}
    wiki.calls.clear()
    await _later(container)
    assert wiki.calls == []

    r = await client.post(f"/api/knowledge/{kid}/check", json={"item_ids": [items[1]]})
    assert r.status_code == 200, r.text
    assert wiki.calls == ["read:2"]
    assert await _text(client, kid, "poprawiona") and not await _text(client, kid, "zmieniona")


async def test_wrong_change_list_field_does_not_hide_changes(client, container):
    wiki, kid, _ = await _setup(client, container, "changes")
    # przepis czyta "id", serwer podaje inne pole: nie wolno uznać, że nic się nie zmieniło
    wiki.id_field, wiki.changed = "contentId", ["2"]
    wiki.pages["2"] = "nowość"
    await _later(container)
    assert await _text(client, kid, "nowość")


@pytest.mark.parametrize("detect", ["changes", "stat"])
async def test_with_change_detection_only_changed_pages_are_read(client, container, detect):
    wiki, kid, items = await _setup(client, container, detect)
    assert (await client.get(f"/api/knowledge/{kid}/index")).json()["automatic"] is True
    wiki.calls.clear()
    await _later(container)
    assert not [c for c in wiki.calls if c.startswith("read")], wiki.calls

    wiki.pages["2"], wiki.versions["2"], wiki.changed = "nowość", 2, ["2"]
    wiki.calls.clear()
    await _later(container)
    assert [c for c in wiki.calls if c.startswith("read")] == ["read:2"]
    assert await _text(client, kid, "nowość")

    # przycisk człowieka czyta od nowa, nawet gdy serwer nie zgłasza zmian
    wiki.changed = []
    wiki.calls.clear()
    await client.post(f"/api/knowledge/{kid}/items/{items[0]}/check")
    assert "read:1" in wiki.calls
