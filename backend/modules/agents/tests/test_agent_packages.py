# SPDX-License-Identifier: LicenseRef-ABPM
"""Instalacja paczki agenta tematycznego: skill z serwerami MCP paczki i agent z tym skillem."""

from __future__ import annotations

import pytest

from modules.mcp_gateway import McpServer, package_data

PACK = {
    "slug": "agent-probny",
    "name": "Agent próbny",
    "description": "Pomaga w próbie.",
    "version": "0.1.0",
    "group": "dev",
    "mcp": ["github"],
    "model": "sonnet",
    "system_prompt": "Pracujesz z repozytoriami.",
    "rules": ["Pytaj przed zmianą."],
    "examples": ["Wypisz otwarte zgłoszenia."],
}


@pytest.fixture
def pack(monkeypatch):
    monkeypatch.setattr(package_data, "AGENT_PACKAGES", [PACK])


async def test_install_needs_servers_then_creates_skill_and_agent(client, container, pack):
    r = await client.post("/api/agents/packages/agent-probny/install", json={})
    assert r.status_code == 422 and "GitHub" in r.json()["error"]["message"]

    me = (await client.get("/api/me")).json()
    async with container.db.sessionmaker() as s:
        s.add(
            McpServer(
                owner_id=me["id"],
                name="GitHub z katalogu",
                transport="http",
                url="https://mcp.example.com/mcp",
                package_slug="github",
                package_version="1.0.0",
            )
        )
        await s.commit()
    done = await client.post("/api/agents/packages/agent-probny/install", json={})
    assert done.status_code == 201, done.text
    body = done.json()
    agent = (await client.get(f"/api/agents/{body['agent_id']}")).json()
    assert agent["name"] == "Agent próbny"
    assert body["skill_id"] in str(agent)
    skill = (await client.get(f"/api/skills/{body['skill_id']}")).json()
    assert len(skill["mcp_servers"]) == 1 and "Pytaj przed zmianą." in skill["instructions"]

    again = await client.post("/api/agents/packages/agent-probny/install", json={})
    assert again.status_code in (409, 422)  # nazwa zajęta: podaj inną
    other = await client.post("/api/agents/packages/agent-probny/install", json={"name": "Drugi"})
    assert other.status_code == 201, other.text


async def test_unknown_agent_package_is_404(client):
    assert (await client.post("/api/agents/packages/nie-ma/install", json={})).status_code == 404
