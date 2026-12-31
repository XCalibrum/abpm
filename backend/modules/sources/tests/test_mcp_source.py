# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import json

import httpx

PAGE = {
    "id": "100",
    "name": "Payments",
    "ver": 3,
    "body": "<h2>Timeout</h2><p>abort after 30 s</p>",
}


class FakeMcp:
    """Serwer MCP po HTTP z narzędziem odczytu i narzędziem zapisu."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.pages = {"100": dict(PAGE)}
        self.field = "body"

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        method = body.get("method")
        if "id" not in body:
            return httpx.Response(202)
        if method == "initialize":
            result = {"protocolVersion": "2025-03-26", "capabilities": {}}
        elif method == "tools/list":
            result = {
                "tools": [
                    {
                        "name": "get_page",
                        "description": "pobiera",
                        "annotations": {"readOnlyHint": True},
                    },
                    {"name": "delete_page", "description": "usuwa"},
                ]
            }
        else:
            params = body["params"]
            self.calls.append((params["name"], params["arguments"]))
            page = self.pages[params["arguments"]["pageId"]]
            data = {"title": page["name"], "version": page["ver"], self.field: page["body"]}
            result = {"content": [{"type": "text", "text": json.dumps(data)}]}
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": result})


class FakeAgent:
    """Model: najpierw próbuje narzędzia zapisu, potem ogląda stronę, na końcu daje przepis."""

    def __init__(self, fake: FakeMcp) -> None:
        self.fake = fake
        self.prompts: list[str] = []

    async def __call__(self, prompt: str, system: str) -> str:
        self.prompts.append(prompt)
        if "nie jest dozwolone" not in prompt:
            return json.dumps({"call": {"tool": "delete_page", "args": {"pageId": "{page_id}"}}})
        if "Wywołano get_page" not in prompt:
            return json.dumps({"call": {"tool": "get_page", "args": {"pageId": "{page_id}"}}})
        recipe = {
            "fetch": {"tool": "get_page", "args": {"pageId": "{page_id}"}},
            "map": {"content": self.fake.field, "title": "title", "version": "version"},
        }
        return "Oto przepis:\n" + json.dumps({"recipe": recipe})


async def test_system_agent_builds_recipe_then_sync_runs_without_model_and_repairs(
    client, container
):
    fake = FakeMcp()
    agent = FakeAgent(fake)
    container.services.http._transport = httpx.MockTransport(fake)
    container.sources.complete = agent
    server = await client.post(
        "/api/mcp/servers",
        json={"name": "Atlas", "transport": "http", "url": "https://mcp.example.test/mcp"},
    )
    assert server.status_code == 201, server.text
    server_id = server.json()["id"]
    r = await client.post(
        "/api/knowledge",
        json={
            "kind": "url",
            "title": "Docs",
            "value": "https://acme.atlassian.net/wiki",
            "config": {"mcp_server_id": server_id},
        },
    )
    assert r.status_code == 201, r.text
    kid = r.json()["id"]
    link = "https://acme.atlassian.net/wiki/spaces/PAY/pages/100/Payments"
    made = await client.post(f"/api/knowledge/{kid}/recipe", json={"link": link})
    assert made.status_code == 200, made.text
    assert made.json()["sample"]["title"] == "Payments"
    assert "30 s" in made.json()["sample"]["text"]
    # narzędzie spoza odczytu nigdy nie zostało wywołane
    assert {name for name, _ in fake.calls} == {"get_page"}

    asked = len(agent.prompts)
    assert (
        await client.post(f"/api/knowledge/{kid}/items", json={"refs": [link]})
    ).status_code == 201
    overview = (await client.post(f"/api/knowledge/{kid}/check")).json()
    assert overview["items"][0]["status"] == "ok", overview["items"][0]
    assert len(agent.prompts) == asked  # przepis działa bez modelu
    hits = (await client.post(f"/api/knowledge/{kid}/search", json={"query": "timeout"})).json()
    assert "abort after 30 s" in hits["items"][0]["text"]

    # serwer zmienia kształt odpowiedzi: agent układa przepis od nowa
    fake.field = "content"
    fake.pages["100"]["body"] = "<p>abort after 60 s</p>"
    overview = (await client.post(f"/api/knowledge/{kid}/check")).json()
    assert overview["items"][0]["status"] == "ok", overview["items"][0]
    assert len(agent.prompts) > asked
    saved = (await client.get(f"/api/knowledge/{kid}")).json()["config"]["recipe"]
    assert saved["map"]["content"] == "content"


async def test_without_read_tools_selection_source_reports_what_to_do(client, container):
    fake = FakeMcp()
    container.services.http._transport = httpx.MockTransport(fake)
    server = await client.post(
        "/api/mcp/servers",
        json={"name": "Atlas", "transport": "http", "url": "https://mcp.example.test/mcp"},
    )
    r = await client.post(
        "/api/knowledge",
        json={
            "kind": "url",
            "title": "Docs",
            "value": "https://acme.atlassian.net/wiki",
            "config": {"mcp_server_id": server.json()["id"], "mcp_tools": ["brak"]},
        },
    )
    kid = r.json()["id"]
    made = await client.post(
        f"/api/knowledge/{kid}/recipe", json={"link": "https://acme.atlassian.net/x/ZA"}
    )
    assert made.status_code == 502 and "narzędzia serwera MCP" in made.text
    assert fake.calls == []


async def test_agent_hint_reaches_the_agent_and_changing_it_drops_the_recipe(client, container):
    fake = FakeMcp()
    agent = FakeAgent(fake)
    container.services.http._transport = httpx.MockTransport(fake)
    container.sources.complete = agent
    server = await client.post(
        "/api/mcp/servers",
        json={"name": "Atlas", "transport": "http", "url": "https://mcp.example.test/mcp"},
    )
    config = {"mcp_server_id": server.json()["id"], "agent_hint": "Use get_page with pageId."}
    body = {
        "kind": "url",
        "title": "Docs",
        "value": "https://acme.atlassian.net/wiki",
        "config": config,
    }
    kid = (await client.post("/api/knowledge", json=body)).json()["id"]
    link = "https://acme.atlassian.net/wiki/spaces/PAY/pages/100/Payments"
    made = await client.post(f"/api/knowledge/{kid}/recipe", json={"link": link})
    assert made.status_code == 200, made.text
    assert "Use get_page with pageId." in agent.prompts[0]

    async def saved() -> dict:
        return (await client.get(f"/api/knowledge/{kid}")).json()["config"]

    # ten sam zapis bez przepisu go nie kasuje, inne wskazówki już tak
    assert (await client.put(f"/api/knowledge/{kid}", json=body)).status_code == 200
    assert (await saved())["recipe"]
    changed = {**body, "config": {**config, "agent_hint": "Something else."}}
    assert (await client.put(f"/api/knowledge/{kid}", json=changed)).status_code == 200
    assert (await saved())["recipe"] is None


async def test_page_fetched_by_two_items_is_returned_once(client, container):
    fake = FakeMcp()
    container.services.http._transport = httpx.MockTransport(fake)
    container.sources.complete = FakeAgent(fake)
    server = await client.post(
        "/api/mcp/servers",
        json={"name": "Atlas", "transport": "http", "url": "https://mcp.example.test/mcp"},
    )
    body = {
        "kind": "url",
        "title": "Docs",
        "value": "https://acme.atlassian.net/wiki",
        "config": {"mcp_server_id": server.json()["id"]},
    }
    kid = (await client.post("/api/knowledge", json=body)).json()["id"]
    # ten sam element wskazany dwa razy: identyfikatorem i adresem
    refs = ["100", "https://acme.atlassian.net/wiki/spaces/PAY/pages/100/Payments"]
    assert (
        await client.post(f"/api/knowledge/{kid}/items", json={"refs": refs})
    ).status_code == 201
    overview = (await client.post(f"/api/knowledge/{kid}/check")).json()
    assert [i["documents"] for i in overview["items"]] == [1, 1], overview["items"]
    assert overview["documents"] == 1
    assert (await client.get(f"/api/knowledge/{kid}/documents")).json()["total"] == 1
    hits = (await client.post(f"/api/knowledge/{kid}/search", json={"query": "timeout"})).json()
    assert len(hits["items"]) == 1
