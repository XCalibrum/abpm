# SPDX-License-Identifier: LicenseRef-ABPM
"""Zakres narzędzi kroku: agent dostaje tylko wskazane, a gdy ich brakuje, krok idzie z pełnym zakresem."""

from __future__ import annotations

import json

from modules.agents import McpServerRef, ScopeServer, ToolScope
from modules.agents.spec import ToolRefIn
from modules.engine.tests.test_engine import _edge, _end, _process, _run, _start, _task

SPEC = {
    "openapi": "3.0.0",
    "info": {"title": "Demo"},
    "servers": [{"url": "https://httpbin.org"}],
    "paths": {
        "/uuid": {"get": {"operationId": "getUuid"}},
        "/ip": {"get": {"operationId": "getIp"}},
    },
}


async def _tooled(client) -> tuple[str, str]:
    svc = (await client.post("/api/services", json={"source": {"text": json.dumps(SPEC)}})).json()
    ops = [o["name"] for o in svc["operations"]][:2]
    skill = await client.post(
        "/api/skills",
        json={"name": "Dwa", "tools": [{"service_id": svc["id"], "operation": o} for o in ops]},
    )
    assert skill.status_code == 201, skill.text
    r = await client.post(
        "/api/agents", json={"name": "Tester", "role": "Tester", "skills": [skill.json()["id"]]}
    )
    assert r.status_code == 201, r.text
    return r.json()["id"], svc["id"]


async def _scoped(client, agent: str, service: str, **extra) -> str:
    scope = {"tools": [{"service_id": service, "operation": "get_uuid"}], "servers": []}
    return await _process(
        client,
        {
            "name": "Zakres",
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [_task("krok", scope=scope, **extra), _end()],
            "edges": [_edge(1, "krok", "end")],
            "start": "krok",
        },
    )


def _service_tools(spec) -> list[str]:
    return [t for t in spec.allowed_tools if t.startswith("mcp__abpm__demo")]


async def test_scope_limits_tools_and_options_list_them(client, container, agent_reply):
    fake = agent_reply(lambda p: "Gotowe")
    agent, service = await _tooled(client)
    options = (await client.get(f"/api/agents/{agent}/tool-scope")).json()
    assert len(options["services"]) == 2 and options["servers"] == []

    run_id = await _start(client, container, await _scoped(client, agent, service))

    assert (await _run(client, run_id))["status"] == "succeeded"
    assert len(_service_tools(fake.specs[0])) == 1
    assert "BRAK_NARZEDZI" in fake.prompts[0]


async def test_missing_tool_retries_with_full_scope(client, container, agent_reply):
    fake = agent_reply(
        lambda p: "Zrobione" if "został zdjęty" in p else "Nie umiem.\nBRAK_NARZEDZI: lista"
    )
    agent, service = await _tooled(client)

    run_id = await _start(client, container, await _scoped(client, agent, service))

    run = await _run(client, run_id)
    assert run["status"] == "succeeded" and run["result"] == "Zrobione"
    assert [len(_service_tools(x)) for x in fake.specs] == [1, 2]
    assert fake.specs[1].resume and fake.specs[1].session_id == fake.specs[0].session_id
    assert "pełnym zakresem" in run["steps"][0]["note"]


async def test_missing_tool_without_fallback_fails_step(client, container, agent_reply):
    fake = agent_reply(lambda p: "BRAK_NARZEDZI: wysyłka poczty")
    agent, service = await _tooled(client)

    run_id = await _start(
        client, container, await _scoped(client, agent, service, scope_fallback=False)
    )

    run = await _run(client, run_id)
    assert run["status"] == "failed" and "wysyłka poczty" in json.dumps(run, ensure_ascii=False)
    assert len(fake.specs) == 1


def test_narrow_only_removes_mcp_tools() -> None:
    scope = ToolScope(servers=[ScopeServer(server_id="s1", tools=["a", "x"])])
    refs = [McpServerRef(server_id="s1", tools=["a", "b"]), McpServerRef(server_id="s2")]
    tools, servers = scope.narrow([ToolRefIn(service_id="u", operation="o")], refs)
    assert tools == [] and [(x.server_id, x.tools) for x in servers] == [("s1", ["a"])]
