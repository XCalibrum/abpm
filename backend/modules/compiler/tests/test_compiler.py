# SPDX-License-Identifier: LicenseRef-ABPM
"""Strażnicy i porównanie bez bazy, a cień na prawdziwych przebiegach silnika z atrapą agenta."""

from __future__ import annotations

import json
import re

from modules import identity, mcp_gateway
from modules.builder.tests.test_builder_base import _call
from modules.compiler import analysis
from modules.engine.tests.test_engine import (
    _agent,
    _edge,
    _end,
    _process,
    _run,
    _task,
    agent_reply,  # noqa: F401
)

PROGRAM = 'def main(data):\n    n = data["params"]["liczba"]\n    return {"podwojone": n * 2, "text": "ok"}\n'


def test_guards_stop_what_the_program_has_not_seen():
    def inputs(kwota: float, waluta: str, pozycje: int) -> dict:
        return {"params": {"kwota": kwota, "waluta": waluta, "poz": [{"n": 1}] * pozycje}}

    rules = analysis.guards([inputs(10 + i, "PLN", 1 + i % 3) for i in range(12)])
    assert analysis.violated(rules, inputs(15, "PLN", 2)) == ""
    assert analysis.violated(rules, inputs(500, "PLN", 2)) == "params.kwota"
    assert analysis.violated(rules, inputs(15, "EUR", 2)) == "params.waluta"
    assert analysis.violated(rules, inputs(15, "PLN", 9)).startswith("params.poz")


def test_comparison_needs_every_field_of_the_agent():
    output = {"a": 2, "b": [{"c": "x "}], "d": True}
    assert analysis.differing(output, {**output, "a": 2.0, "b": [{"c": "x"}], "text": "t"}) == []
    assert analysis.differing(output, {"a": 2, "b": [], "d": 1}) == ["b", "d"]
    assert analysis.differing(output, "tekst") == ["a", "b", "d"]


def test_shape_ignores_values_but_not_fields():
    assert analysis.shape({"params": {"a": 1}}) == analysis.shape({"params": {"a": 2.5}})
    assert analysis.shape({"params": {"a": 1}}) != analysis.shape({"params": {"a": "1"}})
    state = {"data": {"s1": {"x": 1}, "s2": {"y": 1}}, "results": [{"step": "s1", "text": "t"}]}
    got = analysis.step_inputs(state, "s1")
    assert got["data"] == {"s2": {"y": 1}} and "step" not in got and "input" not in got


def _agent_answer(prompt: str, factor: int) -> str:
    number = int(re.findall(r"LICZBA=(\d+)", prompt)[-1]) if "LICZBA=" in prompt else 0
    return f"Gotowe\n```abpm-data\n{json.dumps({'podwojone': number * factor})}\n```"


async def _setup(client, container, agent_reply, factor: list[int]):  # noqa: F811
    def reply(prompt: str) -> str:
        if prompt.startswith("Napisz program"):
            return json.dumps({"script": PROGRAM})
        return _agent_answer(prompt, factor[0])

    fake = agent_reply(reply)
    agent = await _agent(client, "Liczący")
    pid = await _process(
        client,
        {
            "name": "Podwajanie",
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [_task("licz", instructions="Podwój liczbę"), _end()],
            "edges": [_edge(1, "licz", "end")],
            "start": "licz",
            "inputs": {
                "sections": [{"fields": [{"label": "Liczba", "type": "number", "required": True}]}]
            },
        },
    )
    return fake, pid


async def _go(client, container, pid: str, number: int) -> dict:
    r = await client.post(
        "/api/process-runs",
        json={"process_id": pid, "input": f"LICZBA={number}", "values": {"liczba": number}},
    )
    assert r.status_code == 201, r.text
    run_id = r.json()["id"]
    await container.engine.wait(run_id)
    await container.compiler.drain()
    return await _run(client, run_id)


async def _report(client, pid: str) -> dict:
    r = await client.get(f"/api/compiler/processes/{pid}")
    assert r.status_code == 200, r.text
    return r.json()


async def test_off_by_default(client, container, agent_reply):  # noqa: F811
    _, pid = await _setup(client, container, agent_reply, [2])
    await _go(client, container, pid, 1)
    report = await _report(client, pid)
    assert report["enabled"] is False and report["groups"] == []


async def test_program_runs_in_shadow_and_breaks_on_difference(client, container, agent_reply):  # noqa: F811
    for key, value in (("compiler.enabled", True), ("compiler.min_traces", 5)):
        assert (await client.put(f"/api/settings/{key}", json={"value": value})).status_code == 200
    factor = [2]
    fake, pid = await _setup(client, container, agent_reply, factor)
    for number in (1, 2, 3, 4, 9):
        await _go(client, container, pid, number)
    [group] = (await _report(client, pid))["groups"]
    assert group["traces"] == 5 and group["program"]["state"] == "shadow", group
    assert sum(p.startswith("Napisz program") for p in fake.prompts) == 1

    await _go(client, container, pid, 7)
    [group] = (await _report(client, pid))["groups"]
    assert group["match"] == 1 and group["mismatch"] == 0

    factor[0] = 3  # agent zmienia zdanie: wynik i tak bierze się od agenta, a program odpada
    run = await _go(client, container, pid, 8)
    assert run["status"] == "succeeded"
    [group] = (await _report(client, pid))["groups"]
    assert group["mismatch"] == 1 and group["program"]["state"] == "broken"
    assert group["program"]["reason"] == "podwojone"

    async with container.db.sessionmaker() as s:
        uid = (await identity.resolve_principal(s)).user_id
        token = await mcp_gateway.issue(
            s,
            tools=[],
            builtins=["builder_get_step_programs"],
            run_id="run-kp",
            agent_id="agent-kp",
            user_id=uid,
        )
        await s.commit()
    headers = {"Authorization": f"Bearer {token}"}
    err, text = await _call(client, headers, "builder_get_step_programs", process_id=pid)
    assert not err and json.loads(text)["groups"][0]["program"]["state"] == "broken"
    r = await client.delete(f"/api/compiler/programs/{group['program']['id']}")
    assert r.status_code == 204
    assert (await _report(client, pid))["groups"][0]["program"] is None


async def test_enabled_program_replaces_agent_and_control_catches_drift(
    client,
    container,
    agent_reply,  # noqa: F811
):
    for key, value in (("compiler.enabled", True), ("compiler.min_traces", 5)):
        assert (await client.put(f"/api/settings/{key}", json={"value": value})).status_code == 200
    factor = [2]
    fake, pid = await _setup(client, container, agent_reply, factor)
    for number in (1, 20, 3, 4, 5):
        await _go(client, container, pid, number)
    program = (await _report(client, pid))["groups"][0]["program"]
    url = f"/api/compiler/programs/{program['id']}"
    early = await client.put(url, json={"active": True})
    assert early.status_code == 409, early.text  # jeszcze bez zgodnych prób w cieniu
    for number in (6, 7, 8, 9, 10):
        await _go(client, container, pid, number)
    assert (await client.put(url, json={"active": True})).status_code == 204

    container.compiler.draw = lambda: 0.99
    asked = len(fake.prompts)
    run = await _go(client, container, pid, 11)
    assert run["status"] == "succeeded" and len(fake.prompts) == asked  # agent nie był pytany
    step = run["steps"][0]
    assert step["note"] == "Wykonane programem kompilatora, bez agenta." and run["result"] == "ok"
    assert (await _report(client, pid))["groups"][0]["program"]["used"] == 1

    await _go(client, container, pid, 500)  # spoza zakresu: pracuje agent
    assert len(fake.prompts) == asked + 1

    factor[0], container.compiler.draw = 3, lambda: 0.0  # kontrola losowa łapie zmianę
    await _go(client, container, pid, 12)
    program = (await _report(client, pid))["groups"][0]["program"]
    assert program["state"] == "broken" and program["active"] is False
    container.compiler.draw = lambda: 0.99
    asked = len(fake.prompts)
    await _go(client, container, pid, 13)
    assert len(fake.prompts) == asked + 1
