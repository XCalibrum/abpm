# SPDX-License-Identifier: LicenseRef-ABPM
"""Wznawianie od kroku i punkt zatrzymania, także w gałęziach rozgałęzienia."""

# ruff: noqa: F401, F811  (fixture agent_reply importowany z test_engine)

from __future__ import annotations

from typing import Any

from modules.engine.tests.test_engine import (
    _agent,
    _edge,
    _end,
    _process,
    _run,
    _start,
    _task,
    agent_reply,
)
from modules.engine.tests.test_parallel import _branches, _by_title, _parallel, _settle


def _linear(agent: str) -> dict:
    return {
        "name": "Liniowy",
        "start": "lewa",
        "pools": [{"id": "a", "agent_id": agent}],
        "steps": [_task("lewa"), _task("prawa"), _task("podsumuj"), _end()],
        "edges": [
            _edge(1, "lewa", "prawa"),
            _edge(2, "prawa", "podsumuj"),
            _edge(3, "podsumuj", "end"),
        ],
    }


async def _post(client, container, run_id: str, action: str, **body: Any) -> Any:
    r = await client.post(f"/api/process-runs/{run_id}/{action}", json=body)
    await _settle(container)
    return r


async def _linear_run(client, container, agent_reply, reply=_by_title, **start: Any):
    fake = agent_reply(reply)
    pid = await _process(client, _linear(await _agent(client, "Analityk")))
    r = await client.post("/api/process-runs", json={"process_id": pid, **start})
    assert r.status_code == 201, r.text
    await _settle(container)
    return fake, r.json()["id"]


async def test_stop_at_pauses_before_the_step_and_continue_finishes(client, container, agent_reply):
    fake, run_id = await _linear_run(client, container, agent_reply, stop_at="prawa")
    run = await _run(client, run_id)
    assert (run["status"], run["current_step"]) == ("paused", "prawa")
    assert len(fake.prompts) == 1
    assert await container.engine.recover(startup=True) == 0
    r = await _post(client, container, run_id, "continue")
    assert r.status_code == 200, r.text
    assert (await _run(client, run_id))["status"] == "succeeded"
    assert len(fake.prompts) == 3


async def test_resume_from_an_earlier_step_voids_later_results(client, container, agent_reply):
    fake, run_id = await _linear_run(client, container, agent_reply)
    r = await _post(client, container, run_id, "resume", from_step="prawa", stop_at="podsumuj")
    assert r.status_code == 200, r.text
    run = await _run(client, run_id)
    assert (run["status"], run["current_step"]) == ("paused", "podsumuj")
    assert len(fake.prompts) == 4  # powtórzona tylko „prawa”
    assert "wynik Lewa" in fake.prompts[-1]
    voided = [s["step_id"] for s in run["steps"] if s["voided"]]
    assert voided == ["prawa", "podsumuj", "end"]


async def test_unknown_stop_step_is_rejected(client, container, agent_reply):
    _fake, run_id = await _linear_run(client, container, agent_reply)
    r = await _post(client, container, run_id, "resume", from_step="lewa", stop_at="nie_ma")
    assert r.status_code == 409, r.text


async def test_resuming_a_failed_branch_reopens_the_parent(client, container, agent_reply):
    broken = {"on": True}
    agent_reply(lambda p: "FAIL zepsute" if broken["on"] and "„Lewa”" in p else _by_title(p))
    agent = await _agent(client, "Analityk")
    pid = await _process(client, _parallel(agent, _task("lewa"), _task("prawa")))
    run_id = await _start(client, container, pid)
    await _settle(container)
    assert (await _run(client, run_id))["status"] == "failed"
    lewa, _prawa = await _branches(container, run_id)
    broken["on"] = False
    r = await _post(client, container, lewa.id, "resume")
    assert r.status_code == 200, r.text
    run = await _run(client, run_id)
    assert run["status"] == "succeeded", run
    assert [b.status for b in await _branches(container, run_id)] == ["succeeded", "succeeded"]


async def test_resume_from_the_fork_creates_new_branches(client, container, agent_reply):
    agent_reply(_by_title)
    agent = await _agent(client, "Analityk")
    pid = await _process(client, _parallel(agent, _task("lewa"), _task("prawa")))
    run_id = await _start(client, container, pid)
    await _settle(container)
    old = {b.id for b in await _branches(container, run_id)}
    r = await _post(client, container, run_id, "resume", from_step="rozdziel")
    assert r.status_code == 200, r.text
    assert (await _run(client, run_id))["status"] == "succeeded"
    rows = await _branches(container, run_id)
    assert len(rows) == 4
    assert {b.id for b in rows if b.state.get("voided")} == old


async def test_root_cannot_resume_inside_a_branch(client, container, agent_reply):
    agent_reply(_by_title)
    agent = await _agent(client, "Analityk")
    pid = await _process(client, _parallel(agent, _task("lewa"), _task("prawa")))
    run_id = await _start(client, container, pid)
    await _settle(container)
    r = await _post(client, container, run_id, "resume", from_step="lewa")
    assert r.status_code == 409, r.text
    assert "gałęzi" in r.json()["error"]["message"]


async def test_stop_at_inside_a_branch_pauses_only_that_branch(client, container, agent_reply):
    agent_reply(_by_title)
    agent = await _agent(client, "Analityk")
    pid = await _process(client, _parallel(agent, _task("lewa"), _task("prawa")))
    r = await client.post("/api/process-runs", json={"process_id": pid, "stop_at": "prawa"})
    run_id = r.json()["id"]
    await _settle(container)
    assert [b.status for b in await _branches(container, run_id)] == ["succeeded", "paused"]
    assert (await _run(client, run_id))["status"] == "waiting_time"
    r = await _post(client, container, run_id, "continue")
    assert r.status_code == 200, r.text
    assert (await _run(client, run_id))["status"] == "succeeded"


async def test_stop_before_join(client, container, agent_reply):
    agent_reply(_by_title)
    agent = await _agent(client, "Analityk")
    pid = await _process(client, _parallel(agent, _task("lewa"), _task("prawa")))
    r = await client.post("/api/process-runs", json={"process_id": pid, "stop_at": "polacz"})
    run_id = r.json()["id"]
    await _settle(container)
    assert (await _run(client, run_id))["status"] == "paused"
    await _post(client, container, run_id, "continue")
    assert (await _run(client, run_id))["status"] == "succeeded"
