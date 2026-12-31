# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import json
import sys
from pathlib import Path

from sqlalchemy import select

from modules.agents import (
    AgentSpec,
    ResolvedAgentSpec,
    compose,
    effective_mcp_servers,
    effective_tools,
    knowledge_dirs,
)
from modules.audit import AuditLog

DRIVE = Path.cwd().drive  # "C:" na Windows, pusto na Linuksie

SPEC = {
    "openapi": "3.0.0",
    "info": {"title": "Jira"},
    "servers": [{"url": "https://jira.example.com/rest"}],
    "paths": {
        "/issue/{key}": {
            "get": {
                "operationId": "getIssue",
                "parameters": [{"name": "key", "in": "path", "required": True}],
            },
            "put": {
                "operationId": "editIssue",
                "parameters": [{"name": "key", "in": "path", "required": True}],
            },
        }
    },
}
FAKE_MCP = Path(__file__).parents[2] / "mcp_gateway" / "tests" / "fake_stdio_server.py"


async def _service(client) -> str:
    r = await client.post("/api/services", json={"source": {"text": json.dumps(SPEC)}})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _agent(**extra):
    body = {
        "name": "Analityk",
        "role": "Analityk biznesowy",
        "description": "Opis agenta",
        "avatar": {"color": "teal", "variant": 2},
    }
    return {**body, **extra}


async def _tool_skill(client, svc_id: str, name: str = "Zgłoszenia") -> str:
    """Skill dający narzędzie get_issue (agent ma tylko skille)."""
    r = await client.post(
        "/api/skills",
        json={"name": name, "tools": [{"service_id": svc_id, "operation": "get_issue"}]},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def test_phase1_exit_service_tools_visible_and_agent_uses_them(client):
    """Wyjście Fazy 1: usługa → narzędzia MCP → skill z narzędziem → agent (bez uruchamiania)."""
    svc = await _service(client)
    tools = (await client.get("/api/mcp/tools")).json()["items"]
    assert {t["name"] for t in tools} == {"jira__get_issue", "jira__edit_issue"}
    skill = await _tool_skill(client, svc)
    files = await client.post(
        "/api/skills", json={"name": "Pliki", "builtin_tools": ["files_read"]}
    )
    assert files.status_code == 201 and files.json()["builtin_tools"] == ["files_read"]
    r = await client.post("/api/agents", json=_agent(skills=[skill, files.json()["id"]]))
    assert r.status_code == 201, r.text
    agent = r.json()
    assert agent["version"] == 1 and agent["tool_count"] == 2
    assert agent["effective_builtin"] == [{"key": "files_read", "via": ["Pliki"]}]
    assert agent["effective_tools"] == [
        {
            "service_id": svc,
            "operation": "get_issue",
            "name": "jira__get_issue",
            "title": "getIssue",
            "service_name": "Jira",
            "read_only": True,
            "missing": False,
            "via": ["Zgłoszenia"],
        }
    ]
    listing = (await client.get("/api/agents")).json()["items"]
    assert [(a["name"], a["role"], a["description"], a["avatar"]["color"]) for a in listing] == [
        ("Analityk", "Analityk biznesowy", "Opis agenta", "teal")
    ]


async def test_agent_rejects_direct_tools_mcp_and_knowledge_with_a_clear_message(client):
    """Agent ma tylko skille: stare pola są odrzucane czytelnym komunikatem, puste są ignorowane."""
    for field, value in (
        ("tools", [{"service_id": "x", "operation": "y"}]),
        ("mcp_servers", [{"server_id": "x"}]),
        ("knowledge", ["x"]),
        ("builtin_tools", ["shell"]),
        ("builder", ["agents"]),
    ):
        r = await client.post("/api/agents", json=_agent(**{field: value}))
        assert r.status_code == 422, field
        assert "agent ma tylko skille" in r.json()["error"]["issues"][0]["message"]
    ok = await client.post(
        "/api/agents",
        json=_agent(tools=[], mcp_servers=[], knowledge=[], builtin_tools=[], builder=[]),
    )
    assert ok.status_code == 201 and "tools" not in ok.json()["spec"]
    assert "builtin_tools" not in ok.json()["spec"] and "builder" not in ok.json()["spec"]


async def test_update_creates_versions_only_on_change_and_audits(client, container):
    agent = (await client.post("/api/agents", json=_agent())).json()
    spec = agent["spec"]
    same = await client.put(f"/api/agents/{agent['id']}", json=spec)
    assert same.json()["version"] == 1
    spec["rules"] = [{"kind": "focus", "text": "Kryteria akceptacji"}]
    spec["model"] = "opus"
    r = await client.put(f"/api/agents/{agent['id']}", json=spec)
    assert r.status_code == 200 and r.json()["version"] == 2 and r.json()["model"] == "opus"
    versions = (await client.get(f"/api/agents/{agent['id']}/versions")).json()["items"]
    assert [v["version"] for v in versions] == [2, 1]
    async with container.db.sessionmaker() as s:
        actions = list(
            await s.scalars(select(AuditLog.action).where(AuditLog.target_type == "agent"))
        )
    assert actions.count("agent.update") == 1 and "agent.create" in actions


async def test_get_version_falls_back_to_agent_spec_when_history_row_is_missing(client, container):
    from sqlalchemy import delete

    from modules.agents import get_version
    from modules.agents.models import AgentVersion

    agent = (await client.post("/api/agents", json=_agent())).json()
    async with container.db.sessionmaker() as s:
        await s.execute(delete(AgentVersion).where(AgentVersion.agent_id == agent["id"]))
        await s.commit()
        assert (await get_version(s, agent["id"], 1)).name == agent["name"]
        try:
            await get_version(s, agent["id"], 7)
        except Exception as exc:
            assert "wersja agenta" in str(exc).lower() or "nie znaleziono" in str(exc).lower()
        else:
            raise AssertionError("brak błędu dla nieznanej wersji")


async def test_validation_of_blocks_and_references(client):
    r = await client.post("/api/agents", json=_agent(skills=["nie-ma"]))
    paths = [i["path"] for i in r.json()["error"]["issues"]]
    assert r.status_code == 422 and paths == ["skills.0"]
    r = await client.post("/api/agents", json=_agent(model="gpt-4"))
    assert r.status_code == 422
    r = await client.post("/api/agents", json=_agent(avatar={"color": "blue", "variant": 9}))
    assert r.status_code == 422
    assert (await client.post("/api/agents", json=_agent())).status_code == 201
    r = await client.post("/api/agents", json=_agent(name="analityk"))
    assert r.status_code == 409


async def test_skill_can_narrow_mcp_server_to_chosen_tools(client):
    srv = (
        await client.post(
            "/api/mcp/servers",
            json={
                "name": "Przeglądarka",
                "transport": "stdio",
                "command": sys.executable,
                "args": [str(FAKE_MCP)],
            },
        )
    ).json()
    ok = await client.post(
        "/api/skills",
        json={
            "name": "Migawki",
            "mcp_servers": [srv["id"]],
            "mcp_tool_filter": {srv["id"]: ["browser_snapshot"]},
        },
    )
    assert ok.status_code == 201, ok.text
    agent = (await client.post("/api/agents", json=_agent(skills=[ok.json()["id"]]))).json()
    assert agent["effective_mcp"] == [
        {
            "server_id": srv["id"],
            "name": "Przeglądarka",
            "tools": ["browser_snapshot"],
            "missing": False,
            "via": ["Migawki"],
        }
    ]
    bad = await client.post(
        "/api/skills",
        json={
            "name": "Zły filtr",
            "mcp_servers": [srv["id"]],
            "mcp_tool_filter": {srv["id"]: ["nie_ma"]},
        },
    )
    assert bad.status_code == 422 and "nie_ma" in bad.json()["error"]["issues"][0]["message"]
    foreign = await client.post(
        "/api/skills", json={"name": "Obcy", "mcp_tool_filter": {srv["id"]: ["browser_snapshot"]}}
    )
    assert foreign.status_code == 422


async def test_deleted_service_shows_tool_as_missing(client):
    svc = await _service(client)
    skill = await _tool_skill(client, svc)
    agent = (await client.post("/api/agents", json=_agent(skills=[skill]))).json()
    assert (await client.delete(f"/api/services/{svc}")).status_code == 204
    detail = (await client.get(f"/api/agents/{agent['id']}")).json()
    assert detail["effective_tools"][0]["missing"] is True


async def test_duplicate_gets_unique_name_and_own_history(client):
    agent = (await client.post("/api/agents", json=_agent())).json()
    a = (await client.post(f"/api/agents/{agent['id']}/duplicate")).json()
    b = (await client.post(f"/api/agents/{agent['id']}/duplicate")).json()
    assert a["name"] == "Analityk (kopia)" and b["name"] == "Analityk (kopia) 2"
    assert a["version"] == 1 and a["id"] != agent["id"]
    assert (await client.delete(f"/api/agents/{a['id']}")).status_code == 204
    assert (await client.get(f"/api/agents/{a['id']}")).status_code == 404


async def _skill(client, svc: str, name: str = "Analiza zgłoszenia") -> dict:
    r = await client.post(
        "/api/skills",
        json={
            "name": name,
            "instructions": "Przeczytaj zgłoszenie i wypisz ryzyka.",
            "tools": [{"service_id": svc, "operation": "edit_issue"}],
            "output_template": "- Ryzyko: …",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


async def test_prompt_composes_role_rules_skills_and_output(client):
    svc = await _service(client)
    skill = await _skill(client, svc)
    spec = _agent(
        description="Pracuje na zgłoszeniach.",
        goal="Zamień zgłoszenie w kompletne wymagania.",
        rules=[
            {"kind": "on_error", "text": "Zgłoś brak dostępu."},
            {"kind": "focus", "text": "Kryteria akceptacji."},
        ],
        skills=[skill["id"]],
        output_template="## Podsumowanie",
    )
    agent = (await client.post("/api/agents", json=spec)).json()
    assert agent["resolved_skills"] == [
        {"id": skill["id"], "name": "Analiza zgłoszenia", "missing": False}
    ]
    text = (await client.get(f"/api/agents/{agent['id']}/prompt")).json()["prompt"]
    assert "Jesteś agentem „Analityk” w roli: Analityk biznesowy." in text
    assert text.index("# Rola") < text.index("# Główne zadanie") < text.index("# Zasady")
    assert "Zamień zgłoszenie w kompletne wymagania." in text
    assert text.index("Na co zwracać uwagę") < text.index("Gdy coś pójdzie nie tak")
    assert "Narzędzia: jira__edit_issue" in text and "- Ryzyko: …" in text
    assert "# Forma wyniku\n## Podsumowanie" in text


async def test_library_skill_is_shared_and_brings_its_tools(client, container):
    svc = await _service(client)
    skill = await _skill(client, svc)
    assert skill["resolved_tools"][0]["name"] == "jira__edit_issue"
    assert (
        await client.post("/api/skills", json={"name": "analiza ZGŁOSZENIA"})
    ).status_code == 409
    bad = await client.post(
        "/api/skills", json={"name": "Zły", "tools": [{"service_id": "x", "operation": "y"}]}
    )
    assert bad.status_code == 422 and bad.json()["error"]["issues"][0]["path"] == "tools.0"
    src = await client.post(
        "/api/knowledge", json={"kind": "dir", "title": "Repo", "value": f"{DRIVE}/repo"}
    )
    assert src.status_code == 201, src.text
    a = (await client.post("/api/agents", json=_agent(skills=[skill["id"]]))).json()
    with_knowledge = await client.post(
        "/api/skills",
        json={"name": "Z wiedzą", "knowledge": [src.json()["id"]]},
    )
    b = (
        await client.post(
            "/api/agents",
            json=_agent(name="Tester", skills=[skill["id"], with_knowledge.json()["id"]]),
        )
    ).json()
    assert a["skill_count"] == 1 and b["knowledge_count"] == 1
    used = (await client.get(f"/api/skills/{skill['id']}")).json()["used_by"]
    assert used == ["Analityk", "Tester"]

    # zmiana skilla w bibliotece działa od razu u wszystkich agentów
    body = {"name": "Analiza", "instructions": "Nowe", "tools": skill["tools"]}
    assert (await client.put(f"/api/skills/{skill['id']}", json=body)).status_code == 200
    text = (await client.get(f"/api/agents/{b['id']}/prompt")).json()["prompt"]
    assert "## Analiza\nNowe" in text

    async with container.db.sessionmaker() as s:
        spec_a = AgentSpec.model_validate(a["spec"])
        refs = await effective_tools(s, spec_a)
        assert [(r.operation) for r in refs] == ["edit_issue"]
        assert await knowledge_dirs(s, AgentSpec.model_validate(b["spec"])) == [f"{DRIVE}/repo"]

    r = await client.delete(f"/api/skills/{skill['id']}")
    assert r.status_code == 409 and "Analityk" in r.json()["error"]["message"]
    r = await client.delete(f"/api/knowledge/{src.json()['id']}")
    assert r.status_code == 409
    await client.delete(f"/api/agents/{a['id']}")
    await client.delete(f"/api/agents/{b['id']}")
    assert (await client.delete(f"/api/skills/{skill['id']}")).status_code == 204
    await client.delete(f"/api/skills/{with_knowledge.json()['id']}")
    assert (await client.get("/api/skills")).json()["items"] == []


async def test_skill_mcp_servers_are_required_for_agents(client, container):
    server_response = await client.post(
        "/api/mcp/servers",
        json={
            "name": "Przeglądarka skill",
            "transport": "stdio",
            "command": sys.executable,
            "args": [str(FAKE_MCP)],
        },
    )
    assert server_response.status_code == 201, server_response.text
    server = server_response.json()

    skill_response = await client.post(
        "/api/skills",
        json={"name": "Przeglądarka", "mcp_servers": [server["id"]]},
    )
    assert skill_response.status_code == 201, skill_response.text
    skill = skill_response.json()
    assert skill["mcp_servers"] == [server["id"]]
    assert skill["resolved_mcp_servers"] == [
        {"server_id": server["id"], "name": server["name"], "missing": False}
    ]

    invalid = await client.post(
        "/api/skills", json={"name": "Brak serwera", "mcp_servers": ["missing"]}
    )
    assert invalid.status_code == 422
    assert invalid.json()["error"]["issues"][0]["path"] == "mcp_servers.0"

    agent = (await client.post("/api/agents", json=_agent(skills=[skill["id"]]))).json()
    async with container.db.sessionmaker() as s:
        refs = await effective_mcp_servers(s, AgentSpec.model_validate(agent["spec"]))
    assert [(ref.server_id, ref.tools) for ref in refs] == [(server["id"], None)]
    usage = await client.get(f"/api/agents/mcp-servers/{server['id']}/usage")
    assert usage.json()["used_by"] == ["Analityk"]
    missing_usage = await client.get("/api/agents/mcp-servers/missing/usage")
    assert missing_usage.status_code == 404


def test_builtin_tool_groups_map_to_cli_names():
    spec = ResolvedAgentSpec(name="Dev", builtin_tools=["files_read", "shell"])
    assert spec.allowed_builtin_tools() == ["Read", "Glob", "Grep", "Bash"]
    assert "Praca" in compose(spec)


async def test_remote_knowledge_can_reference_a_credential(client):
    credential = await client.post(
        "/api/credentials",
        json={"name": "Dokumentacja token", "kind": "bearer", "secret": {"token": "tajny"}},
    )
    credential_id = credential.json()["id"]
    source = await client.post(
        "/api/knowledge",
        json={
            "kind": "url",
            "title": "Prywatna dokumentacja",
            "value": "https://docs.example.com",
            "credential_id": credential_id,
        },
    )
    assert source.status_code == 201, source.text
    assert source.json()["credential_id"] == credential_id
    listing = await client.get("/api/credentials")
    assert listing.json()["items"][0]["used_by"] == ["źródło wiedzy „Prywatna dokumentacja”"]
    removed = await client.delete(f"/api/credentials/{credential_id}")
    assert removed.status_code == 409
    assert "Prywatna dokumentacja" in removed.json()["error"]["message"]

    missing = await client.post(
        "/api/knowledge",
        json={
            "kind": "repo",
            "title": "Nieistniejące",
            "value": "https://example.com/repo",
            "credential_id": "missing",
        },
    )
    assert missing.status_code == 422
    assert missing.json()["error"]["issues"][0]["path"] == "credential_id"


async def test_toolset_usage_lists_skills_and_agents_of_a_service(client):
    svc_id = await _service(client)
    skill_id = await _tool_skill(client, svc_id)
    await client.post("/api/agents", json=_agent(skills=[skill_id]))

    usage = (await client.get(f"/api/agents/toolsets/{svc_id}/usage")).json()
    assert [k["id"] for k in usage["used_by_skills"]] == [skill_id]
    assert [a["name"] for a in usage["used_by_agents"]] == ["Analityk"]
    assert usage["used_by_knowledge"] == []

    empty = (await client.get("/api/agents/toolsets/builder/usage")).json()
    assert empty == {"used_by_agents": [], "used_by_skills": [], "used_by_knowledge": []}
