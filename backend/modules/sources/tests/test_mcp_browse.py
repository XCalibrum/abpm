# SPDX-License-Identifier: LicenseRef-ABPM
"""Adres z serwerem MCP dowolnego systemu: agent układa przeglądanie, człowiek wybiera, indeks pobiera."""

from __future__ import annotations

import json

import httpx

TOOLS = ["list_projects", "list_files", "read_file"]


def fake_repo(calls: list[str]):
    """Serwer MCP repozytorium: projekty, pliki i ich treść."""

    def handle(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if "id" not in body:
            return httpx.Response(202)
        if body["method"] == "initialize":
            result = {"protocolVersion": "2025-03-26", "capabilities": {}}
        elif body["method"] == "tools/list":
            result = {"tools": [{"name": n, "annotations": {"readOnlyHint": True}} for n in TOOLS]}
        else:
            name, args = body["params"]["name"], body["params"]["arguments"]
            calls.append(name)
            if name == "list_projects":
                data = {"projects": [{"id": "7", "name": "Sklep"}]}
            elif name == "list_files":
                assert args == {"project": "7"}
                data = {"files": [{"path": "7/README.md", "name": "README"}]}
            else:
                data = {"text": "# Zwroty\n\nZwrot zatwierdza kierownik.", "name": "README"}
            result = {"content": [{"type": "text", "text": json.dumps(data)}]}
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": result})

    return handle


class Agent:
    def __init__(self) -> None:
        self.asked: list[str] = []

    async def __call__(self, prompt: str, system: str) -> str:
        if '"roots"' in system:
            self.asked.append("browse")
            # pierwsza próba ze zgadniętymi polami musi zostać odrzucona z podglądem odpowiedzi
            guessed = "w elementach nie ma pola" not in prompt
            return json.dumps(
                {
                    "recipe": {
                        "roots": {
                            "tool": "list_projects",
                            "args": {},
                            "items": "projects",
                            "id": "id",
                            "title": "name",
                            "container": True,
                        },
                        "top": {
                            "tool": "list_files",
                            "args": {"project": "{id}"},
                            "items": "files",
                            "id": "path",
                            "title": "heading" if guessed else "name",
                        },
                    }
                }
            )
        self.asked.append("fetch")
        return json.dumps(
            {
                "recipe": {
                    "fetch": {"tool": "read_file", "args": {"path": "{id}"}},
                    "map": {"content": "text", "title": "name"},
                }
            }
        )


async def test_browse_pick_and_index_through_any_mcp_server(client, container):
    calls: list[str] = []
    agent = Agent()
    container.services.http._transport = httpx.MockTransport(fake_repo(calls))
    container.sources.complete = agent
    server = await client.post(
        "/api/mcp/servers",
        json={"name": "Repo", "transport": "http", "url": "https://mcp.example.test/mcp"},
    )
    source = {
        "kind": "url",
        "title": "Repozytorium",
        "value": "https://git.example.test/sklep",
        "config": {"mcp_server_id": server.json()["id"]},
    }
    created = await client.post("/api/knowledge", json=source)
    assert created.status_code == 201, created.text
    kid = created.json()["id"]
    overview = (await client.get(f"/api/knowledge/{kid}/index")).json()
    # adres systemu nie jest sam dokumentem: lista czeka na wybór
    assert (overview["browsable"], overview["hierarchical"], overview["items"]) == (True, True, [])

    async def browse(ref: str = "") -> list[dict]:
        r = await client.get(f"/api/knowledge/{kid}/browse", params={"ref": ref})
        assert r.status_code == 200, r.text
        return r.json()["items"]

    [project] = await browse()
    assert (project["title"], project["selectable"]) == ("Sklep", False)
    [readme] = await browse(project["ref"])
    assert (readme["ref"], readme["selectable"], readme["expandable"]) == (
        "7/README.md",
        True,
        False,
    )
    # jedna odrzucona próba i jedna przyjęta, potem przepis działa bez modelu
    assert agent.asked == ["browse", "browse"]

    added = await client.post(f"/api/knowledge/{kid}/items", json={"refs": [readme["ref"]]})
    assert added.status_code == 201, added.text
    overview = (await client.post(f"/api/knowledge/{kid}/check")).json()
    assert overview["items"][0]["status"] == "ok", overview["items"][0]
    hits = (await client.post(f"/api/knowledge/{kid}/search", json={"query": "zwrot"})).json()
    assert "kierownik" in hits["items"][0]["text"]
    assert (await browse(project["ref"]))[0]["added"]

    # zapis formularza bez przepisu nie kasuje tego, co ułożył agent
    source["config"]["check_minutes"] = 120
    saved = await client.put(f"/api/knowledge/{kid}", json=source)
    assert saved.status_code == 200, saved.text
    recipe = saved.json()["config"]["recipe"]
    assert {"roots", "top", "fetch"} <= set(recipe)
