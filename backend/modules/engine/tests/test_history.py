# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

from modules import agents, mcp_gateway
from modules.engine import history
from modules.engine.tests.test_engine import _agent, _edge, _end, _process, _start, _task


def _grant(agent_id: str, user_id: str | None) -> mcp_gateway.Grant:
    return mcp_gateway.Grant("g", None, agent_id, user_id, frozenset(), frozenset())


async def test_agent_runs_search_finds_own_work_for_the_owner_only(client, container, agent_reply):
    agent_reply(lambda p: "Sprawdzono faktury FV/11/2026 i FV/12/2026, obie poprawne.")
    me = (await client.get("/api/me")).json()["id"]
    agent = await _agent(client, "Księgowa")
    pid = await _process(
        client,
        {
            "name": "Faktury",
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [_task("sprawdz", title="Sprawdź faktury"), _end()],
            "edges": [_edge(1, "sprawdz", "end")],
            "start": "sprawdz",
        },
    )
    await _start(client, container, pid, "Faktury z dziś")
    tool = history.builtins(container.db.sessionmaker)["agent_runs_search"]
    out = await tool.handler(_grant(agent, me), {"query": "faktury FV/12"})
    assert "Proces „Faktury”" in out and "FV/12/2026" in out and "/runs/" in out
    assert "Brak wyników" in await tool.handler(_grant(agent, me), {"query": "umowa"})
    other = (
        await client.post("/api/users", json={"username": "ola", "roles": ["executor"]})
    ).json()
    assert "Brak wyników" in await tool.handler(_grant(agent, other["id"]), {"query": ""})


def test_tool_only_for_agents_that_remember():
    remember = agents.AgentSpec.model_validate(
        {"name": "Pamiętliwy", "role": "Analityk", "memory_mode": "remember"}
    )
    forget = agents.AgentSpec.model_validate(
        {"name": "Zapominalski", "role": "Analityk", "memory_mode": "forget"}
    )
    assert history.tools_for(remember) == ["agent_runs_search"]
    assert history.tools_for(forget) == []
