# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from app.core.outbound import HttpFactory
from modules.audit import AuditLog
from modules.mcp_gateway.interchange import parse

FAKE = Path(__file__).with_name("fake_stdio_server.py")


@pytest.fixture
def remote(container):
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if "id" not in body:
            return httpx.Response(202)
        result = {"tools": [{"name": "search"}]} if body["method"] == "tools/list" else {}
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": result})

    container.services.http = HttpFactory(transport=httpx.MockTransport(handler))


def desktop_file(token: str = "jawny-token") -> str:
    return json.dumps(
        {
            "mcpServers": {
                "fs": {
                    "command": sys.executable,
                    "args": [str(FAKE)],
                    "env": {"FAKE_TOKEN": "sekret-env-77", "BRAK": "${BRAK}"},
                    "disabled": False,
                },
                "wiki": {
                    "type": "http",
                    "url": "https://mcp.example.com/mcp",
                    "headers": {"Authorization": f"Bearer {token}", "X-Inne": "1"},
                },
            },
            "inputs": [],
        }
    )


def test_parse_variants():
    vscode, _ = parse({"servers": {"a": {"type": "sse", "url": "https://x.example/sse"}}})
    assert vscode[0].transport == "http" and "SSE" in vscode[0].warnings[0]
    single, _ = parse({"command": "npx", "args": ["-y", "pkg"], "timeout": 5})
    assert single[0].transport == "stdio" and single[0].args == ["-y", "pkg"]
    assert "timeout" in single[0].warnings[0]
    drafts, notes = parse(json.loads(desktop_file()))
    assert notes == ["Pominięte pola pliku: inputs."]
    assert drafts[0].missing_env == ["BRAK"] and drafts[0].env["FAKE_TOKEN"] == "sekret-env-77"
    assert drafts[1].bearer_secret == "jawny-token" and "X-Inne" in drafts[1].warnings[0]
    with pytest.raises(Exception, match="Popraw plik"):
        parse({"cos": 1})
    with pytest.raises(Exception, match="Popraw plik"):
        parse({"mcpServers": {str(i): {"command": "x"} for i in range(51)}})


async def test_preview_saves_and_starts_nothing(client, remote):
    r = await client.post("/api/mcp/servers/import/preview", json={"text": desktop_file()})
    assert r.status_code == 200, r.text
    fs, wiki = r.json()["items"]
    assert fs["transport"] == "stdio" and fs["missing_env"] == ["BRAK"] and fs["error"] is None
    assert wiki["credential"] == {"status": "new", "name": "MCP wiki"}
    assert "jawny-token" not in r.text and "sekret-env-77" not in r.text
    assert (await client.get("/api/mcp/servers")).json()["total"] == 0


async def test_stdio_requires_confirmation(client, remote):
    r = await client.post("/api/mcp/servers/import", json={"text": desktop_file()})
    assert r.status_code == 422 and "Zatwierdź" in r.text
    assert (await client.get("/api/mcp/servers")).json()["total"] == 0


async def test_import_creates_servers_credential_and_discovers(client, remote):
    r = await client.post(
        "/api/mcp/servers/import",
        json={
            "text": desktop_file(),
            "confirm_commands": True,
            "choices": [{"index": 0, "env": {"BRAK": "uzupelnione"}}, {"index": 1}],
        },
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["created"] == ["fs", "wiki"] and body["missing"] == {}
    servers = {x["name"]: x for x in (await client.get("/api/mcp/servers")).json()["items"]}
    assert (
        servers["fs"]["env_names"] == ["BRAK", "FAKE_TOKEN"] and servers["fs"]["last_error"] is None
    )
    assert [t["name"] for t in servers["wiki"]["tools"]] == ["search"]
    creds = (await client.get("/api/credentials")).json()["items"]
    assert [c["name"] for c in creds] == ["MCP wiki"]
    assert servers["wiki"]["credential_id"] == creds[0]["id"]


async def test_export_has_no_secrets_and_round_trips(client, container, remote):
    await client.post(
        "/api/mcp/servers/import",
        json={"text": desktop_file(), "confirm_commands": True},
    )
    exported = await client.get("/api/mcp/servers/export")
    assert exported.status_code == 200
    text = exported.text
    assert "sekret-env-77" not in text and "jawny-token" not in text
    data = exported.json()["mcpServers"]
    assert data["fs"]["env"] == {"BRAK": "${BRAK}", "FAKE_TOKEN": "${FAKE_TOKEN}"}
    assert data["wiki"]["headers"] == {"Authorization": "Bearer ${MCP_WIKI}"}
    async with container.db.sessionmaker() as s:
        actions = list(
            await s.scalars(select(AuditLog.action).where(AuditLog.action.like("mcp.%")))
        )
    assert sorted(actions) == ["mcp.export", "mcp.import"]

    # czysta baza: usuwamy serwery, poświadczenie zostaje (placeholder dopasowany po nazwie)
    for srv in (await client.get("/api/mcp/servers")).json()["items"]:
        await client.delete(f"/api/mcp/servers/{srv['id']}")
    preview = (await client.post("/api/mcp/servers/import/preview", json={"text": text})).json()[
        "items"
    ]
    assert preview[0]["missing_env"] == ["BRAK", "FAKE_TOKEN"]
    assert preview[1]["credential"]["status"] == "existing"
    r = await client.post("/api/mcp/servers/import", json={"text": text, "confirm_commands": True})
    assert r.status_code == 201, r.text
    assert r.json()["missing"] == {"fs": ["BRAK", "FAKE_TOKEN"]}
    assert len((await client.get("/api/credentials")).json()["items"]) == 1


async def test_collisions_skip_replace_rename(client, remote):
    one = json.dumps({"mcpServers": {"wiki": {"url": "https://mcp.example.com/mcp"}}})
    first = (await client.post("/api/mcp/servers/import", json={"text": one})).json()
    assert first["created"] == ["wiki"]
    old_id = first["ids"][0]
    preview = (await client.post("/api/mcp/servers/import/preview", json={"text": one})).json()
    assert preview["items"][0]["conflict_id"] == old_id
    assert (await client.post("/api/mcp/servers/import", json={"text": one})).json()["skipped"] == [
        "wiki"
    ]
    other = json.dumps({"mcpServers": {"wiki": {"url": "https://inny.example.com/mcp"}}})
    replaced = await client.post(
        "/api/mcp/servers/import",
        json={"text": other, "choices": [{"index": 0, "action": "replace"}]},
    )
    assert replaced.json()["replaced"] == ["wiki"] and replaced.json()["ids"] == [old_id]
    renamed = await client.post(
        "/api/mcp/servers/import",
        json={"text": other, "choices": [{"index": 0, "action": "rename"}]},
    )
    assert renamed.json()["created"] == ["wiki (2)"]
    items = (await client.get("/api/mcp/servers")).json()["items"]
    assert {(x["name"], x["url"]) for x in items} == {
        ("wiki", "https://inny.example.com/mcp"),
        ("wiki (2)", "https://inny.example.com/mcp"),
    }


async def test_blocked_address_is_rejected(client, remote):
    bad = json.dumps({"mcpServers": {"meta": {"url": "http://169.254.169.254/latest"}}})
    preview = (await client.post("/api/mcp/servers/import/preview", json={"text": bad})).json()
    assert "zablokowany" in preview["items"][0]["error"]
    r = await client.post("/api/mcp/servers/import", json={"text": bad})
    assert r.status_code == 422 and "zablokowany" in r.text
    assert (
        await client.post("/api/mcp/servers/import/preview", json={"text": "{"})
    ).status_code == 422
