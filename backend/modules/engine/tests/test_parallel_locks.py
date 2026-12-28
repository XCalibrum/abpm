# SPDX-License-Identifier: LicenseRef-ABPM
"""Transakcja na rozgałęzieniu: blokady rekordów, czekanie, limit czasu, zakleszczenie i cofanie zapisów."""

# ruff: noqa: F401, F811  (fixture agent_reply importowany z test_engine)

from __future__ import annotations

from itertools import pairwise
from typing import Any

from sqlalchemy import select

from modules import objects
from modules.engine import ProcessRun
from modules.engine.tests.test_engine import (
    _agent,
    _complete,
    _edge,
    _end,
    _process,
    _run,
    _start,
    _task,
    agent_reply,
)
from modules.engine.tests.test_parallel import _ack, _branches, _by_title, _parallel, _settle
from modules.objects.models import RecordLock, RunWriteJournal


async def _object(client) -> str:
    r = await client.post(
        "/api/objects",
        json={
            "name": "Konto",
            "fields": [
                {"key": "numer", "label": "Numer", "type": "text", "unique": True},
                {"key": "stan", "label": "Stan", "type": "text"},
            ],
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _record(client, oid: str, numer: str, stan: str) -> str:
    r = await client.post(
        f"/api/objects/{oid}/records", json={"data": {"numer": numer, "stan": stan}}
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _records(client, oid: str) -> dict[str, str]:
    items = (await client.get(f"/api/objects/{oid}/records")).json()["items"]
    return {i["data"]["numer"]: i["data"].get("stan", "") for i in items}


def _save(sid: str, oid: str, numer: str, stan: str) -> dict:
    return {
        "id": sid,
        "pool": "system",
        "kind": "object_save",
        "title": sid.capitalize(),
        "object_id": oid,
        "record_mode": "upsert",
        "record_key": "numer",
        "record_map": {"numer": f"const:{numer}", "stan": f"const:{stan}"},
    }


def _spec(agent: str, steps: list[dict], edges: list[tuple[str, str]], **fork: Any) -> dict:
    """``rozdziel`` → dwie gałęzie → ``polacz`` → koniec."""
    return {
        "name": "Transakcja",
        "start": "rozdziel",
        "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
        "steps": [
            {"id": "rozdziel", "pool": "system", "kind": "fork", "title": "Rozdziel", **fork},
            {"id": "polacz", "pool": "system", "kind": "join", "title": "Połącz"},
            *steps,
            _end(),
        ],
        "edges": [_edge(i, a, b) for i, (a, b) in enumerate([*edges, ("polacz", "end")])],
    }


def _two(agent: str, a: list[dict], b: list[dict], **fork: Any) -> dict:
    edges = [("rozdziel", a[0]["id"]), ("rozdziel", b[0]["id"])]
    for chain in (a, b):
        edges += [(x["id"], y["id"]) for x, y in pairwise(chain)]
        edges.append((chain[-1]["id"], "polacz"))
    return _spec(agent, [*a, *b], edges, **fork)


async def _go(client, container, spec: dict) -> str:
    pid = await _process(client, spec)
    run_id = await _start(client, container, pid)
    await _settle(container)
    return run_id


async def _open_task(client, run_id: str | None = None) -> dict:
    items = (await client.get("/api/tasks")).json()["items"]
    return next(t for t in items if t["status"] == "open" and run_id in (None, t["run_id"]))


async def _locks(container) -> tuple[int, int]:
    async with container.db.sessionmaker() as s:
        return (
            len(list(await s.scalars(select(RecordLock)))),
            len(list(await s.scalars(select(RunWriteJournal)))),
        )


async def _setup(client, agent_reply):
    agent_reply(_by_title)
    agent = await _agent(client, "Analityk")
    oid = await _object(client)
    rid = await _record(client, oid, "1", "start")
    return agent, oid, rid


async def test_locked_record_rejects_manual_edit_and_commit_releases(
    client, container, agent_reply
):
    agent, oid, rid = await _setup(client, agent_reply)
    spec = _two(
        agent,
        [_save("zapis", oid, "1", "nowy"), _ack("czekaj")],
        [_task("lewa")],
        transaction=True,
    )
    await _go(client, container, spec)
    r = await client.patch(f"/api/objects/{oid}/records/{rid}", json={"data": {"stan": "ręcznie"}})
    if r.status_code == 405:
        r = await client.put(
            f"/api/objects/{oid}/records/{rid}", json={"data": {"stan": "ręcznie"}}
        )
    assert r.status_code == 409, r.text
    assert "zmieniany przez przebieg" in r.json()["error"]["message"]
    assert (await _records(client, oid))["1"] == "nowy"  # odczyt nie czeka
    task = await _open_task(client)
    await _complete(client, container, task, task["run_id"])
    await _settle(container)
    assert await _locks(container) == (0, 0)


async def test_failure_rolls_back_updates_and_created_records(client, container, agent_reply):
    agent_reply(lambda p: "FAIL zepsute" if "„Lewa”" in p else "ok")
    agent = await _agent(client, "Analityk")
    oid = await _object(client)
    await _record(client, oid, "1", "start")
    spec = _two(
        agent,
        [_save("zmien", oid, "1", "nowy"), _save("dodaj", oid, "2", "nowy")],
        [_ack("czekaj"), _task("lewa")],
        transaction=True,
    )
    run_id = await _go(client, container, spec)
    assert (await _records(client, oid)) == {"1": "nowy", "2": "nowy"}
    task = await _open_task(client)
    await _complete(client, container, task, task["run_id"])
    await _settle(container)
    run = await _run(client, run_id)
    assert run["status"] == "failed"
    assert "Cofnięto zapisy rekordów: 2" in run["error"]
    assert (await _records(client, oid)) == {"1": "start"}
    assert await _locks(container) == (0, 0)


async def test_without_transaction_nothing_is_locked_or_undone(client, container, agent_reply):
    agent_reply(lambda p: "FAIL zepsute")
    agent = await _agent(client, "Analityk")
    oid = await _object(client)
    # nieudana gałąź rusza dopiero po zapisie: inaczej zależnie od kolejności zatrzymałaby go, zanim powstał
    spec = _two(agent, [_save("zapis", oid, "2", "nowy")], [_ack("czekaj"), _task("lewa")])
    run_id = await _go(client, container, spec)
    assert (await _records(client, oid)) == {"2": "nowy"}
    task = await _open_task(client)
    await _complete(client, container, task, task["run_id"])
    await _settle(container)
    assert (await _run(client, run_id))["status"] == "failed"
    assert (await _records(client, oid)) == {"2": "nowy"}
    assert await _locks(container) == (0, 0)


async def test_cancel_rolls_back(client, container, agent_reply):
    agent, oid, _rid = await _setup(client, agent_reply)
    spec = _two(
        agent,
        [_save("zapis", oid, "1", "nowy"), _ack("czekaj")],
        [_ack("drugie")],
        transaction=True,
    )
    run_id = await _go(client, container, spec)
    r = await client.post(f"/api/process-runs/{run_id}/cancel")
    assert r.status_code == 200, r.text
    await _settle(container)
    assert (await _records(client, oid)) == {"1": "start"}
    assert await _locks(container) == (0, 0)


async def test_other_process_waits_for_the_lock(client, container, agent_reply):
    agent, oid, _rid = await _setup(client, agent_reply)
    holder = _two(
        agent,
        [_save("zapis", oid, "1", "od-posiadacza"), _ack("czekaj")],
        [_task("lewa")],
        transaction=True,
    )
    await _go(client, container, holder)
    other = {
        "name": "Obcy",
        "start": "zapis",
        "pools": [{"id": "system", "system": True}],
        "steps": [
            _save("zapis", oid, "1", "od-obcego"),
            {"id": "end", "pool": "system", "kind": "end", "title": "Koniec"},
        ],
        "edges": [_edge(1, "zapis", "end")],
    }
    second = await _go(client, container, other)
    run = await _run(client, second)
    assert run["status"] == "waiting_time"
    assert run["steps"][0]["status"] == "waiting" and "blokadę" in run["steps"][0]["note"]
    task = await _open_task(client)
    await _complete(client, container, task, task["run_id"])
    await _settle(container)
    assert (await _run(client, second))["status"] == "succeeded"
    assert (await _records(client, oid))["1"] == "od-obcego"


async def test_lock_timeout_fails_the_waiting_step(client, container, agent_reply):
    agent, oid, _rid = await _setup(client, agent_reply)
    spec = _two(
        agent,
        [_save("zapis", oid, "1", "a"), _ack("czekaj")],
        [_ack("potem"), _save("drugi", oid, "1", "b")],
        transaction=True,
        lock_timeout_seconds=1,
    )
    run_id = await _go(client, container, spec)
    potem = next(b for b in await _branches(container, run_id) if b.current_step == "potem")
    task = await _open_task(client, potem.id)
    await _complete(client, container, task, potem.id)
    await _settle(container)
    async with container.db.sessionmaker() as s:
        row = await s.get(ProcessRun, potem.id)
        assert row is not None and row.status == "waiting_time", row.error
        state = dict(row.state)
        state["lock_wait"] = {**state["lock_wait"], "since": "2000-01-01T00:00:00+00:00"}
        row.state = state
        row.wake_at = row.created_at
        await s.commit()
    await container.engine.tick()
    await _settle(container)
    run = await _run(client, run_id)
    assert run["status"] == "failed" and "Lock timeout" in run["error"], run
    assert (await _records(client, oid))["1"] == "start"


async def test_crossing_writes_are_a_deadlock(client, container, agent_reply):
    agent, oid, _rid = await _setup(client, agent_reply)
    await _record(client, oid, "2", "start")
    spec = _two(
        agent,
        [_save("x1", oid, "1", "a"), _ack("czekaj_a"), _save("x2", oid, "2", "a")],
        [_save("y2", oid, "2", "b"), _ack("czekaj_b"), _save("y1", oid, "1", "b")],
        transaction=True,
    )
    run_id = await _go(client, container, spec)
    first, second = await _branches(container, run_id)
    for branch in (first, second):
        task = await _open_task(client, branch.id)
        await client.post(f"/api/tasks/{task['id']}/complete", json={})
        await _settle(container)
    run = await _run(client, run_id)
    assert run["status"] == "failed" and "Zakleszczenie" in run["error"], run
    assert (await _records(client, oid)) == {"1": "start", "2": "start"}
    assert await _locks(container) == (0, 0)


async def test_sister_may_write_after_the_first_branch_finished(client, container, agent_reply):
    agent, oid, _rid = await _setup(client, agent_reply)
    spec = _two(
        agent,
        [_save("zapis", oid, "1", "a")],
        [_ack("potem"), _save("drugi", oid, "1", "b")],
        transaction=True,
    )
    run_id = await _go(client, container, spec)
    task = await _open_task(client)
    await _complete(client, container, task, task["run_id"])
    await _settle(container)
    assert (await _run(client, run_id))["status"] == "succeeded"
    assert (await _records(client, oid))["1"] == "b"
    assert await _locks(container) == (0, 0)


async def test_first_mode_undoes_only_the_losers(client, container, agent_reply):
    agent, oid, _rid = await _setup(client, agent_reply)
    spec = _two(
        agent,
        [_save("przegrany", oid, "2", "x"), _ack("czekaj")],
        [_ack("potem"), _save("zwyciezca", oid, "1", "wygrana")],
        transaction=True,
    )
    spec["steps"][1]["join_mode"] = "first"
    run_id = await _go(client, container, spec)
    assert set(await _records(client, oid)) == {"1", "2"}
    potem = next(b for b in await _branches(container, run_id) if b.current_step == "potem")
    task = await _open_task(client, potem.id)
    await _complete(client, container, task, potem.id)
    await _settle(container)
    assert (await _run(client, run_id))["status"] == "succeeded"
    assert (await _records(client, oid)) == {"1": "wygrana"}
    assert await _locks(container) == (0, 0)


async def test_branch_in_transaction_cannot_be_resumed_alone(client, container, agent_reply):
    agent_reply(lambda p: "FAIL zepsute")
    agent = await _agent(client, "Analityk")
    oid = await _object(client)
    spec = _two(agent, [_save("zapis", oid, "1", "a")], [_task("lewa")], transaction=True)
    run_id = await _go(client, container, spec)
    lewa = (await _branches(container, run_id))[1]
    r = await client.post(f"/api/process-runs/{lewa.id}/resume", json={})
    assert r.status_code == 409 and "Rozdziel" in r.json()["error"]["message"], r.text
