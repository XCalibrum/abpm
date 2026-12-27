# SPDX-License-Identifier: LicenseRef-ABPM
"""Delegacja do sub-agentów na skryptowym wykonawcy (wywołuje narzędzie tak jak robi to CLI przez MCP)."""

from __future__ import annotations

import asyncio
from typing import Any

from app.core.errors import DomainError
from modules import agents, mcp_gateway
from modules.identity import Principal, deps
from modules.runtime import AgentRun, RunOutcome, RunSpec, delegation
from modules.settings import MAX_DELEGATION_DEPTH, MAX_DELEGATIONS, MAX_PARALLEL_RUNS


class ScriptedRuntime:
    """``DELEGATE <agent>|<zadanie>`` woła narzędzie (kilka linii = kilka wywołań), ``SLEEP`` czeka,
    ``FAIL`` kończy błędem, reszta odpowiada ``wynik: <prompt>``."""

    name = "scripted"

    def __init__(self, container: Any) -> None:
        self.container = container
        self.tool_results: dict[str, list[str]] = {}

    async def run(self, spec: RunSpec, on_event: Any, cancel: asyncio.Event) -> RunOutcome:
        run_id = spec.workdir.name
        if spec.prompt.startswith("SLEEP"):
            await cancel.wait()
            return RunOutcome(status="cancelled", exit_code=-1)
        if spec.prompt.startswith("FAIL"):
            return RunOutcome(status="failed", exit_code=1, result={"result": "Awaria sub-agenta"})
        if spec.prompt.startswith("DELEGATE"):
            tool = delegation.builtins(self.container.runs)[delegation.DELEGATE]
            grant = mcp_gateway.Grant("g", run_id, None, None, frozenset(), frozenset())
            for line in spec.prompt.splitlines():
                agent, task = line.removeprefix("DELEGATE ").split("|", 1)
                try:
                    out = await tool.handler(grant, {"agent": agent, "task": task})
                except DomainError as exc:
                    out = f"BŁĄD: {exc.message}"
                self.tool_results.setdefault(run_id, []).append(out)
            text = "\n".join(self.tool_results[run_id])
            return RunOutcome(status="succeeded", exit_code=0, result={"result": text})
        return RunOutcome(
            status="succeeded",
            exit_code=0,
            result={"result": f"wynik: {spec.prompt}", "cost_usd": 0.01, "num_turns": 2},
        )


async def _agent(client, name: str, subs: list[str] | None = None) -> str:
    body = {"name": name, "sub_agents": [{"agent_id": i, "hint": "do prac"} for i in subs or []]}
    r = await client.post("/api/agents", json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _run(client, runtime, agent_id: str, prompt: str) -> dict:
    r = await client.post("/api/runs", json={"agent_id": agent_id, "prompt": prompt})
    assert r.status_code == 201, r.text
    await runtime.container.runs.wait(r.json()["id"])
    return (await client.get(f"/api/runs/{r.json()['id']}")).json()


def _setup(container) -> ScriptedRuntime:
    rt = ScriptedRuntime(container)
    container.runs.runtime = rt
    return rt


async def test_delegation_returns_result_and_links_child_run(client, container):
    rt = _setup(container)
    worker = await _agent(client, "Pracownik")
    boss = await _agent(client, "Szef", [worker])
    run = await _run(client, rt, boss, "DELEGATE Pracownik|policz to")
    assert run["status"] == "succeeded"
    assert run["result_text"] == "wynik: policz to"
    events = [e for e in run["events"] if e["kind"] == "delegation"]
    assert [e["data"]["status"] for e in events] == ["running", "succeeded"]
    child_id = events[0]["data"]["child_run_id"]
    child = (await client.get(f"/api/runs/{child_id}")).json()
    assert child["parent_run_id"] == run["id"] and child["depth"] == 1
    assert child["agent_id"] == worker and child["delegation_task"] == "policz to"
    assert run["sub_agents"] == {"runs": 1, "cost_usd": 0.01, "num_turns": 2}
    top = (await client.get("/api/runs")).json()["items"]
    assert [r["id"] for r in top] == [run["id"]]
    every = (await client.get("/api/runs?include_children=true")).json()["items"]
    assert {r["id"] for r in every} == {run["id"], child_id}


async def test_delegation_works_with_single_slot(client, container):
    """Rodzic trzyma jedyny slot, dziecko omija kolejkę (inaczej zakleszczenie)."""
    rt = _setup(container)
    assert (
        await client.put(f"/api/settings/{MAX_PARALLEL_RUNS}", json={"value": 1})
    ).status_code == 200
    worker = await _agent(client, "Pracownik")
    boss = await _agent(client, "Szef", [worker])
    run = await asyncio.wait_for(_run(client, rt, boss, "DELEGATE Pracownik|zrób"), timeout=20)
    assert run["status"] == "succeeded" and run["result_text"] == "wynik: zrób"


async def test_agent_outside_list_is_refused_with_readable_error(client, container):
    rt = _setup(container)
    other = await _agent(client, "Obcy")
    worker = await _agent(client, "Pracownik")
    boss = await _agent(client, "Szef", [worker])
    run = await _run(client, rt, boss, "DELEGATE Obcy|zrób")
    assert "nie jest Twoim sub-agentem" in run["result_text"] and "Pracownik" in run["result_text"]
    assert other not in run["result_text"]
    assert not [e for e in run["events"] if e["kind"] == "delegation"]


async def test_depth_and_count_limits(client, container):
    rt = _setup(container)
    assert (
        await client.put(f"/api/settings/{MAX_DELEGATION_DEPTH}", json={"value": 1})
    ).status_code == 200
    leaf = await _agent(client, "Liść")
    middle = await _agent(client, "Środek", [leaf])
    boss = await _agent(client, "Szef", [middle])
    run = await _run(client, rt, boss, "DELEGATE Środek|DELEGATE Liść|x")
    assert "głębokość" in run["result_text"]  # Środek (głębokość 1) nie może już delegować
    assert (
        await client.put(f"/api/settings/{MAX_DELEGATION_DEPTH}", json={"value": 3})
    ).status_code == 200
    assert (
        await client.put(f"/api/settings/{MAX_DELEGATIONS}", json={"value": 1})
    ).status_code == 200
    worker = await _agent(client, "Pracownik")
    boss2 = await _agent(client, "Szef 2", [worker])
    run = await _run(client, rt, boss2, "DELEGATE Pracownik|a\nDELEGATE Pracownik|b")
    assert run["result_text"].splitlines()[0] == "wynik: a"
    assert "limit delegacji" in run["result_text"].splitlines()[1]


async def test_child_failure_returns_error_to_parent(client, container):
    rt = _setup(container)
    worker = await _agent(client, "Pracownik")
    boss = await _agent(client, "Szef", [worker])
    run = await _run(client, rt, boss, "DELEGATE Pracownik|FAIL")
    assert run["status"] == "succeeded"
    assert "nie wykonał zadania" in run["result_text"]
    last = [e for e in run["events"] if e["kind"] == "delegation"][-1]["data"]
    assert last["status"] == "failed"


async def test_cancelling_parent_cancels_running_child(client, container):
    _setup(container)
    worker = await _agent(client, "Pracownik")
    boss = await _agent(client, "Szef", [worker])
    r = await client.post(
        "/api/runs", json={"agent_id": boss, "prompt": "DELEGATE Pracownik|SLEEP"}
    )
    parent_id = r.json()["id"]
    child_id = None
    for _ in range(100):
        async with container.db.sessionmaker() as s:
            from sqlalchemy import select

            child_id = await s.scalar(
                select(AgentRun.id).where(AgentRun.parent_run_id == parent_id)
            )
        if child_id:
            break
        await asyncio.sleep(0.05)
    assert child_id
    await asyncio.sleep(0.2)
    assert (await client.post(f"/api/runs/{parent_id}/cancel")).status_code == 202
    await asyncio.wait_for(container.runs.wait(parent_id), timeout=15)
    await asyncio.wait_for(container.runs.wait(child_id), timeout=15)
    assert (await client.get(f"/api/runs/{child_id}")).json()["status"] == "cancelled"


async def test_tools_are_visible_only_with_sub_agents():
    plain = agents.AgentSpec(name="Zwykły")
    with_sub = agents.AgentSpec(name="Szef", sub_agents=[agents.SubAgentRef(agent_id="x")])
    assert delegation.tools_for(plain) == []
    assert delegation.tools_for(with_sub) == [delegation.DELEGATE, delegation.LIST]


async def test_sub_agents_of_one_owner_are_limited_by_the_pool(client, container):
    """Sub-agenci omijają pulę, więc całe drzewo delegacji ma limit działających sub-agentów równy puli."""
    rt = _setup(container)
    assert (
        await client.put(f"/api/settings/{MAX_PARALLEL_RUNS}", json={"value": 1})
    ).status_code == 200
    leaf = await _agent(client, "Liść")
    middle = await _agent(client, "Środek", [leaf])
    boss = await _agent(client, "Szef", [middle])
    run = await asyncio.wait_for(_run(client, rt, boss, "DELEGATE Środek|DELEGATE Liść|x"), 20)
    assert "Pracuje już 1 sub-agentów (limit 1)" in run["result_text"]


async def test_delegations_list_and_trail_for_nested_delegations(client, container):
    rt = _setup(container)
    leaf = await _agent(client, "Liść")
    middle = await _agent(client, "Środek", [leaf])
    other = await _agent(client, "Inny")
    boss = await _agent(client, "Szef", [middle, other])
    run = await _run(client, rt, boss, "DELEGATE Środek|DELEGATE Liść|policz\nDELEGATE Inny|b")

    items = (await client.get(f"/api/runs/{run['id']}/delegations")).json()["items"]
    assert [(i["agent_name"], i["status"]) for i in items] == [
        ("Środek", "succeeded"),
        ("Inny", "succeeded"),
    ]
    assert items[0]["task"] == "DELEGATE Liść|policz"
    deeper = (await client.get(f"/api/runs/{items[0]['id']}/delegations")).json()["items"]
    assert [i["agent_name"] for i in deeper] == ["Liść"]

    detail = (await client.get(f"/api/runs/{deeper[0]['id']}/delegation")).json()
    assert [r["id"] for r in detail["trail"]] == [run["id"], items[0]["id"]]
    assert detail["run"]["task"] == "policz" and detail["run"]["result"] == "wynik: policz"


async def test_delegation_view_masks_secrets(client, container):
    rt = _setup(container)
    worker = await _agent(client, "Pracownik")
    boss = await _agent(client, "Szef", [worker])
    run = await _run(client, rt, boss, "DELEGATE Pracownik|zaloguj password=Tajne123456")
    item = (await client.get(f"/api/runs/{run['id']}/delegations")).json()["items"][0]
    child = (await client.get(f"/api/runs/{item['id']}/delegation")).json()["run"]
    for text in (item["task"], item["result"], child["task"], child["result"]):
        assert "Tajne123456" not in text and "zaloguj" in text


async def test_delegation_view_hides_foreign_runs(client, container):
    rt = _setup(container)
    worker = await _agent(client, "Pracownik")
    boss = await _agent(client, "Szef", [worker])
    run = await _run(client, rt, boss, "DELEGATE Pracownik|a")
    child = (await client.get(f"/api/runs/{run['id']}/delegations")).json()["items"][0]["id"]

    async def stranger() -> Principal:
        return Principal("obcy", "obcy", "Obcy", permissions=frozenset({"agent.run"}))

    app = client._transport.app
    app.dependency_overrides[deps.current_user] = stranger
    try:
        for path in (
            f"/api/runs/{run['id']}/delegations",
            f"/api/runs/{child}/delegation",
            f"/api/runs/{child}/stream",
        ):
            assert (await client.get(path)).status_code == 404, path
    finally:
        app.dependency_overrides.clear()
