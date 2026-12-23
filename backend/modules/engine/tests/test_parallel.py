# SPDX-License-Identifier: LicenseRef-ABPM
"""Rozgałęzienie równoległe: gałęzie jako przebiegi potomne, tryby „wszystkie” i „pierwsza”, błędy, anulowanie."""

from __future__ import annotations

import asyncio
from typing import Any

from sqlalchemy import select

from modules.engine import ProcessRun, StepRun
from modules.engine.tests.test_engine import (
    _agent,
    _complete,
    _edge,
    _end,
    _process,
    _run,
    _start,
    _task,
)


def _fork(**extra: Any) -> dict:
    return {"id": "rozdziel", "pool": "system", "kind": "fork", "title": "Rozdziel", **extra}


def _join(mode: str = "all") -> dict:
    return {"id": "polacz", "pool": "system", "kind": "join", "title": "Połącz", "join_mode": mode}


def _ack(sid: str) -> dict:
    return {
        "id": sid,
        "pool": "system",
        "kind": "manual",
        "title": sid.capitalize(),
        "ack": True,
        "instructions": "Potwierdź",
    }


def _parallel(agent: str, a: dict, b: dict, mode: str = "all", **fork: Any) -> dict:
    return {
        "name": "Równoległy",
        "start": "rozdziel",
        "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
        "steps": [_fork(**fork), a, b, _join(mode), _task("podsumuj"), _end()],
        "edges": [
            _edge(1, "rozdziel", a["id"]),
            _edge(2, "rozdziel", b["id"]),
            _edge(3, a["id"], "polacz"),
            _edge(4, b["id"], "polacz"),
            _edge(5, "polacz", "podsumuj"),
            _edge(6, "podsumuj", "end"),
        ],
    }


async def _settle(container) -> None:
    """Czeka, aż żaden przebieg nie pracuje (przebieg główny i gałęzie)."""
    for _ in range(100):
        busy = [t for t in container.engine._driving if not t.done()]
        if not busy:
            return
        await asyncio.wait(busy, timeout=5)
    raise AssertionError("silnik nie skończył pracy")


async def _branches(container, run_id: str) -> list[ProcessRun]:
    async with container.db.sessionmaker() as s:
        rows = list(await s.scalars(select(ProcessRun).where(ProcessRun.parent_run_id == run_id)))
    return sorted(rows, key=lambda r: r.branch_index or 0)


async def _launch(client, container, agent_reply, reply, a, b, mode="all", **fork):
    fake = agent_reply(reply)
    agent = await _agent(client, "Analityk")
    pid = await _process(client, _parallel(agent, a, b, mode, **fork))
    run_id = await _start(client, container, pid)
    await _settle(container)
    return fake, run_id


def _by_title(prompt: str) -> str:
    for name in ("Lewa", "Prawa", "Podsumuj"):
        if f"Twój krok: „{name}”" in prompt:
            return f"wynik {name}"
    return "inne"


async def test_all_waits_for_both_branches_and_merges_results(client, container, agent_reply):
    fake, run_id = await _launch(
        client,
        container,
        agent_reply,
        _by_title,
        _task("lewa"),
        _task("prawa"),
        branch_names=["Analiza", "Ryzyko"],
    )
    run = await _run(client, run_id)
    assert run["status"] == "succeeded", run
    last = fake.prompts[-1]
    assert "wynik Lewa" in last and "wynik Prawa" in last
    branches = await _branches(container, run_id)
    assert [(b.branch_name, b.status) for b in branches] == [
        ("Analiza", "succeeded"),
        ("Ryzyko", "succeeded"),
    ]
    assert [s["kind"] for s in run["steps"]] == ["fork", "join", "task", "end"]


async def test_lists_show_only_the_root_run(client, container, agent_reply):
    _fake, run_id = await _launch(
        client, container, agent_reply, _by_title, _task("lewa"), _task("prawa")
    )
    page = (await client.get("/api/process-runs")).json()
    assert [r["id"] for r in page["items"]] == [run_id]


async def test_all_waits_for_human_branch(client, container, agent_reply):
    _fake, run_id = await _launch(
        client, container, agent_reply, _by_title, _task("lewa"), _ack("odhacz")
    )
    run = await _run(client, run_id)
    assert run["status"] == "waiting_time" and run["current_step"] == "rozdziel"
    tasks = (await client.get("/api/tasks")).json()["items"]
    await _complete(client, container, tasks[0], tasks[0]["run_id"])
    await _settle(container)
    assert (await _run(client, run_id))["status"] == "succeeded"


async def test_all_fails_when_a_branch_fails_and_cancels_the_rest(client, container, agent_reply):
    _fake, run_id = await _launch(
        client,
        container,
        agent_reply,
        lambda p: "FAIL zepsute" if "„Lewa”" in p else "ok",
        _task("lewa"),
        _ack("odhacz"),
    )
    run = await _run(client, run_id)
    assert run["status"] == "failed"
    assert "Gałąź 1" in run["error"]
    lewa, odhacz = await _branches(container, run_id)
    assert (lewa.status, odhacz.status) == ("failed", "cancelled")
    assert "Gałąź 1" in (odhacz.error or "")
    open_tasks = (await client.get("/api/tasks")).json()["items"]
    assert [t for t in open_tasks if t["status"] == "open"] == []


async def test_first_goes_on_after_the_first_branch(client, container, agent_reply):
    fake, run_id = await _launch(
        client, container, agent_reply, _by_title, _task("lewa"), _ack("odhacz"), mode="first"
    )
    run = await _run(client, run_id)
    assert run["status"] == "succeeded", run
    _lewa, odhacz = await _branches(container, run_id)
    assert odhacz.status == "cancelled" and odhacz.error == "Wygrała inna gałąź."
    assert "wynik Lewa" in fake.prompts[-1]


async def test_first_skips_a_failed_branch(client, container, agent_reply):
    _fake, run_id = await _launch(
        client,
        container,
        agent_reply,
        lambda p: "FAIL zepsute" if "„Lewa”" in p else "ok",
        _task("lewa"),
        _ack("odhacz"),
        mode="first",
    )
    assert (await _run(client, run_id))["status"] == "waiting_time"
    tasks = [t for t in (await client.get("/api/tasks")).json()["items"] if t["status"] == "open"]
    await _complete(client, container, tasks[0], tasks[0]["run_id"])
    await _settle(container)
    assert (await _run(client, run_id))["status"] == "succeeded"


async def test_first_fails_when_every_branch_failed(client, container, agent_reply):
    _fake, run_id = await _launch(
        client,
        container,
        agent_reply,
        lambda p: "FAIL zepsute",
        _task("lewa"),
        _task("prawa"),
        mode="first",
    )
    run = await _run(client, run_id)
    assert run["status"] == "failed"
    assert "Wszystkie gałęzie" in run["error"]


async def test_cancel_stops_every_branch(client, container, agent_reply):
    _fake, run_id = await _launch(
        client, container, agent_reply, _by_title, _ack("jeden"), _ack("dwa")
    )
    r = await client.post(f"/api/process-runs/{run_id}/cancel")
    assert r.status_code == 200, r.text
    await _settle(container)
    assert [b.status for b in await _branches(container, run_id)] == ["cancelled", "cancelled"]
    assert (await _run(client, run_id))["status"] == "cancelled"


async def test_deleting_the_run_removes_branches(client, container, agent_reply):
    _fake, run_id = await _launch(
        client, container, agent_reply, _by_title, _task("lewa"), _task("prawa")
    )
    r = await client.post("/api/process-runs/delete", json={"ids": [run_id]})
    assert r.status_code == 200, r.text
    assert await _branches(container, run_id) == []
    async with container.db.sessionmaker() as s:
        assert list(await s.scalars(select(StepRun))) == []


async def test_waiting_parent_is_woken_when_the_notification_was_lost(
    client, container, agent_reply
):
    _fake, run_id = await _launch(
        client, container, agent_reply, _by_title, _ack("jeden"), _ack("dwa")
    )
    async with container.db.sessionmaker() as s:
        for row in await s.scalars(select(ProcessRun).where(ProcessRun.parent_run_id == run_id)):
            row.status = "succeeded"
        await s.commit()
    assert await container.engine._wake_forks() == 1
    await _settle(container)
    assert (await _run(client, run_id))["status"] == "succeeded"


async def test_nested_forks(client, container, agent_reply):
    agent_reply(_by_title)
    agent = await _agent(client, "Analityk")
    spec = _parallel(agent, _task("lewa"), _task("prawa"))
    spec["steps"] += [
        {"id": "wew", "pool": "system", "kind": "fork", "title": "Wew"},
        {"id": "wew_koniec", "pool": "system", "kind": "join", "title": "Wew koniec"},
        _task("trzecia"),
    ]
    spec["edges"] = [
        _edge(1, "rozdziel", "wew"),
        _edge(2, "rozdziel", "prawa"),
        _edge(3, "wew", "lewa"),
        _edge(4, "wew", "trzecia"),
        _edge(7, "lewa", "wew_koniec"),
        _edge(8, "trzecia", "wew_koniec"),
        _edge(9, "wew_koniec", "polacz"),
        _edge(4_0, "prawa", "polacz"),
        _edge(5, "polacz", "podsumuj"),
        _edge(6, "podsumuj", "end"),
    ]
    pid = await _process(client, spec)
    run_id = await _start(client, container, pid)
    await _settle(container)
    run = await _run(client, run_id)
    assert run["status"] == "succeeded", run


async def test_detail_and_timeline_show_branches(client, container, agent_reply):
    _fake, run_id = await _launch(
        client,
        container,
        agent_reply,
        _by_title,
        _task("lewa"),
        _task("prawa"),
        branch_names=["Analiza", "Ryzyko"],
    )
    run = await _run(client, run_id)
    assert [(b["branch_name"], b["status"]) for b in run["branches"]] == [
        ("Analiza", "succeeded"),
        ("Ryzyko", "succeeded"),
    ]
    assert run["rolled_back"] == 0 and run["lost_race"] is False
    first = run["branches"][0]
    assert [x["title"] for x in first["output_data"]] == ["Lewa"]
    assert [x["title"] for x in first["steps"]] == ["Lewa"]
    assert first["input_data"] == []
    events = (await client.get(f"/api/process-runs/{run_id}/timeline")).json()["events"]
    lanes = {e["title"]: e["branch"] for e in events}
    assert lanes["Lewa"] == "Analiza" and lanes["Prawa"] == "Ryzyko"
    assert [e["started_at"] for e in events] == sorted(e["started_at"] for e in events)
    child = run["branches"][0]
    detail = await client.get(f"/api/process-runs/{child['id']}")
    assert detail.json()["parent_run_id"] == run_id


async def test_loser_of_first_wins_is_marked(client, container, agent_reply):
    _fake, run_id = await _launch(
        client,
        container,
        agent_reply,
        _by_title,
        _task("lewa"),
        _ack("odhacz"),
        mode="first",
    )
    run = await _run(client, run_id)
    loser = next(b for b in run["branches"] if b["status"] == "cancelled")
    assert (await client.get(f"/api/process-runs/{loser['id']}")).json()["lost_race"] is True
