# SPDX-License-Identifier: LicenseRef-ABPM
"""Zadanie „Popraw proces”: zmiana procesu po zatwierdzeniu, dwa tryby (wykonaj od nowa, kontynuuj)."""

from __future__ import annotations

import asyncio
import json

from modules.engine.tests.test_engine import _agent, _edge, _end, _process, _task
from modules.human import HumanTask, visible_set
from modules.identity import Principal, User
from modules.repair.tests.test_start_repair import (
    ONLY_ORDER,
    PAYLOAD,
    _events,
    _good,
    _runs,
    _send,
    _setup,
)

OBJECT = {
    "name": "Klient",
    "fields": [
        {"label": "Numer", "type": "text", "required": True, "unique": True},
        {"label": "Nazwa", "type": "text", "required": True},
    ],
}


async def _tasks(client, kind: str) -> list[dict]:
    items = (await client.get("/api/tasks")).json()["items"]
    return [t for t in items if t["kind"] == kind]


async def test_start_case_offers_process_fix_and_run_mode_starts_waiting_event(
    client, container, agent_reply
):
    agent_reply(
        lambda p: _good(orderid={"path": "Id", "confidence": 95, "reason": "Id zamówienia"})
    )
    hook = await _setup(client, ONLY_ORDER, {"orderid": {"event": "Ref"}})
    await _send(client, container, hook, PAYLOAD)
    [resume] = await _tasks(client, "repair")
    [fix] = await _tasks(client, "repair_process")
    meta = fix["prefill"]["$repair"]
    assert meta["modes"] == ["run"] and meta["changes"][0]["after"] == "pole zdarzenia „Id”"
    assert "Ref" in meta["changes"][0]["before"]

    bad = await client.post(
        f"/api/tasks/{fix['id']}/complete",
        json={"decision": "approve", "values": {"mode": "continue"}},
    )
    assert bad.status_code == 409  # dla startu nie ma czego kontynuować
    none = await client.post(f"/api/tasks/{fix['id']}/complete", json={"decision": "approve"})
    assert none.status_code == 422

    ok = await client.post(
        f"/api/tasks/{fix['id']}/complete", json={"decision": "approve", "values": {"mode": "run"}}
    )
    assert ok.status_code == 200, ok.text
    await asyncio.sleep(0.4)
    [run] = await _runs(client, container)
    assert run["status"] == "succeeded" and "OrderId: 1" in run["input"]
    [event] = await _events(client, hook)
    assert event["status"] == "done"
    # proces poprawiony na stałe: kolejne zdarzenie startuje bez żadnego zadania
    detail = (await client.get(f"/api/processes/{run['process_id']}")).json()
    assert detail["spec"]["trigger"]["params"] == {"orderid": {"event": "Id"}}
    assert detail["published_version"] == 2 and not detail.get("has_unpublished_changes")
    await _send(client, container, hook, {"Id": "2"})
    assert len(await _runs(client, container)) == 2
    assert await _tasks(client, "repair") == []
    stale = await client.get(f"/api/tasks/{resume['id']}")
    assert stale.json()["status"] == "cancelled"  # dane tego zdarzenia nie czekają już na nikogo


async def test_rejecting_process_fix_leaves_process_untouched(client, container, agent_reply):
    agent_reply(lambda p: _good(orderid={"path": "Id", "confidence": 95}))
    hook = await _setup(client, ONLY_ORDER, {"orderid": {"event": "Ref"}})
    await _send(client, container, hook, PAYLOAD)
    [fix] = await _tasks(client, "repair_process")
    r = await client.post(f"/api/tasks/{fix['id']}/complete", json={"decision": "reject"})
    assert r.status_code == 200
    detail = (await client.get("/api/processes")).json()["items"][0]
    assert detail["published_version"] == 1
    assert len(await _tasks(client, "repair")) == 1  # dane tego zdarzenia dalej czekają


async def test_apply_only_after_data_task_was_resolved_keeps_event_started_once(
    client, container, agent_reply
):
    agent_reply(lambda p: _good(orderid={"path": "Id", "confidence": 95}))
    hook = await _setup(client, ONLY_ORDER, {"orderid": {"event": "Ref"}})
    await _send(client, container, hook, PAYLOAD)
    [resume] = await _tasks(client, "repair")
    [fix] = await _tasks(client, "repair_process")
    await client.post(
        f"/api/tasks/{resume['id']}/complete", json={"decision": "approve", "values": {}}
    )
    await asyncio.sleep(0.3)
    again = await client.post(
        f"/api/tasks/{fix['id']}/complete", json={"decision": "approve", "values": {"mode": "run"}}
    )
    assert again.status_code == 409  # sprawa rozstrzygnięta, zostaje samo „Zastosuj”
    ok = await client.post(
        f"/api/tasks/{fix['id']}/complete",
        json={"decision": "approve", "values": {"mode": "apply"}},
    )
    assert ok.status_code == 200, ok.text
    await asyncio.sleep(0.3)
    assert len(await _runs(client, container)) == 1


async def test_run_mode_survives_rejecting_the_data_task_first(client, container, agent_reply):
    agent_reply(lambda p: _good(orderid={"path": "Id", "confidence": 95}))
    hook = await _setup(client, ONLY_ORDER, {"orderid": {"event": "Ref"}})
    await _send(client, container, hook, PAYLOAD)
    [resume] = await _tasks(client, "repair")
    [fix] = await _tasks(client, "repair_process")
    await client.post(f"/api/tasks/{resume['id']}/complete", json={"decision": "reject"})
    [fix] = await _tasks(client, "repair_process")
    assert fix["prefill"]["$repair"]["modes"] == ["run", "apply"]
    ok = await client.post(
        f"/api/tasks/{fix['id']}/complete", json={"decision": "approve", "values": {"mode": "run"}}
    )
    assert ok.status_code == 200, ok.text
    await asyncio.sleep(0.4)
    [run] = await _runs(client, container)
    assert run["status"] == "succeeded"


async def _step_setup(client, typo: str) -> tuple[str, str]:
    oid = (await client.post("/api/objects", json=OBJECT)).json()["id"]
    await client.post(f"/api/objects/{oid}/publish", json={})
    agent = await _agent(client, "Agent")
    await _process(
        client,
        {
            "name": "Przyjęcie",
            "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
            "steps": [
                {
                    "id": "zapis",
                    "pool": "system",
                    "kind": "object_save",
                    "title": "Zapis klienta",
                    "object_id": oid,
                    "record_map": {"numer": typo, "nazwa": "input:o.nazwa"},
                },
                _end(),
            ],
            "edges": [_edge(1, "zapis", "end")],
            "start": "zapis",
            "trigger": {"kind": "event", "event": "dane"},
        },
    )
    hook = (
        await client.post(
            "/api/trigger-services", json={"name": "Hook", "kind": "webhook", "event_name": "dane"}
        )
    ).json()
    return oid, hook["id"]


FIX = json.dumps(
    {
        "summary": "Zła ścieżka numeru w kroku zapisu.",
        "fixes": [],
        "needs": [],
        "process_patch": [
            {"op": "record_map", "step": "zapis", "field": "numer", "source": "input:o.id"},
            {"op": "hack_all", "step": "zapis"},
            {"op": "record_map", "step": "nie_ma", "field": "numer", "source": "input:x"},
        ],
    }
)


async def _fail_step(client, container, hook: str) -> str:
    r = await client.post(
        f"/api/trigger-services/{hook}/test-event",
        json={"payload": {"o": {"id": "7", "nazwa": "Acme"}}},
    )
    assert r.status_code == 202
    await asyncio.sleep(0.4)
    run_id = (await client.get("/api/process-runs")).json()["items"][0]["id"]
    await container.engine.wait(run_id)
    await container.repair.wait()
    return run_id


async def test_continue_mode_publishes_fix_and_resumes_failed_run_on_new_definition(
    client, container, agent_reply
):
    oid, hook = await _step_setup(client, "input:o.idd")
    agent_reply(lambda p: FIX)
    run_id = await _fail_step(client, container, hook)
    assert (await client.get(f"/api/process-runs/{run_id}")).json()["status"] == "failed"
    [fix] = await _tasks(client, "repair_process")
    meta = fix["prefill"]["$repair"]
    assert (
        meta["modes"] == ["continue", "run"] and len(meta["changes"]) == 1
    )  # obce operacje odpadły
    r = await client.post(
        f"/api/tasks/{fix['id']}/complete",
        json={"decision": "approve", "values": {"mode": "continue"}},
    )
    assert r.status_code == 200, r.text
    await asyncio.sleep(0.5)
    await container.engine.wait(run_id)
    run = (await client.get(f"/api/process-runs/{run_id}")).json()
    assert run["status"] == "succeeded", run
    rows = (await client.get(f"/api/objects/{oid}/records")).json()["items"]
    assert [x["data"] for x in rows] == [{"numer": "7", "nazwa": "Acme"}]
    cases = (await client.get("/api/repair/cases?all=true")).json()["items"]
    assert cases[0]["status"] == "resolved" and cases[0]["resolution"]["process"] == "applied"
    assert (await client.get("/api/repair/cases?all=true&run_id=brak")).json()["items"] == []
    assert len((await client.get("/api/repair/cases?all=true")).json()["items"]) == len(cases)


async def test_run_mode_starts_new_run_and_discards_the_failed_one(client, container, agent_reply):
    oid, hook = await _step_setup(client, "input:o.idd")
    agent_reply(lambda p: FIX)
    run_id = await _fail_step(client, container, hook)
    [fix] = await _tasks(client, "repair_process")
    r = await client.post(
        f"/api/tasks/{fix['id']}/complete", json={"decision": "approve", "values": {"mode": "run"}}
    )
    assert r.status_code == 200, r.text
    await asyncio.sleep(0.5)
    runs = await _runs(client, container)
    assert len(runs) == 2
    old = next(x for x in runs if x["id"] == run_id)
    new = next(x for x in runs if x["id"] != run_id)
    assert old["status"] == "cancelled" and new["status"] == "succeeded"
    assert len((await client.get(f"/api/objects/{oid}/records")).json()["items"]) == 1


async def test_dirty_draft_blocks_applying_the_fix(client, container, agent_reply):
    _oid, hook = await _step_setup(client, "input:o.idd")
    agent_reply(lambda p: FIX)
    await _fail_step(client, container, hook)
    [fix] = await _tasks(client, "repair_process")
    pid = (await client.get("/api/processes")).json()["items"][0]["id"]
    spec = (await client.get(f"/api/processes/{pid}")).json()["spec"]
    spec["description"] = "Ktoś właśnie edytuje"
    await client.put(f"/api/processes/{pid}", json=spec)
    r = await client.post(
        f"/api/tasks/{fix['id']}/complete", json={"decision": "approve", "values": {"mode": "run"}}
    )
    assert r.status_code == 409 and "szkicu" in r.json()["error"]["message"]
    assert (await client.get(f"/api/tasks/{fix['id']}")).json()["status"] == "open"


def _task_row(kind: str) -> HumanTask:
    return HumanTask(id=kind, run_id="r", step_id="s", kind=kind, title="t", owner_id="u")


async def test_resume_task_needs_run_permission_and_process_task_needs_edit_permission(db):
    runner = Principal("u", "u", "u", permissions=frozenset({"process.run", "task.work"}))
    editor = Principal("e", "e", "e", permissions=frozenset({"process.manage", "task.work"}))
    nobody = Principal("n", "n", "n", permissions=frozenset({"audit.read"}))
    rows = [_task_row("repair"), _task_row("repair_process")]
    # zadania naprawy zależą tylko od uprawnień
    async with db.sessionmaker() as s:
        s.add(User(id="u", username="u", display_name="u"))
        await s.flush()
        s.add_all(rows)
        await s.commit()
        assert await visible_set(s, rows, runner) == {"repair"}
        assert "repair_process" in await visible_set(s, rows, editor)
        assert await visible_set(s, rows, nobody) == set()


_ = (_task,)
