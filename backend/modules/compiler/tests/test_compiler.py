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
    _start,
    _task,
    agent_reply,  # noqa: F401
)

PROGRAM = (
    'def main(data):\n    n = int(data["input"])\n    return {"podwojone": n * 2, "text": "ok"}\n'
)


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
    got = analysis.step_inputs("wejście", state, "s1")
    assert got["data"] == {"s2": {"y": 1}} and got["step"] == {}


def _agent_answer(prompt: str, factor: int) -> str:
    number = int(re.findall(r"LICZBA=(\d+)", prompt)[-1]) if "LICZBA=" in prompt else 0
    return f"Gotowe\n```abpm-data\n{json.dumps({'podwojone': number * factor})}\n```"


async def _setup(client, container, agent_reply, factor: list[int]):  # noqa: F811
    program = PROGRAM.replace('int(data["input"])', 'int(data["input"].split("=")[1])')

    def reply(prompt: str) -> str:
        if prompt.startswith("Napisz program"):
            return json.dumps({"script": program})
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
        },
    )
    return fake, pid


async def _go(client, container, pid: str, number: int) -> dict:
    run_id = await _start(client, container, pid, f"LICZBA={number}")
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
    for number in range(1, 6):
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
