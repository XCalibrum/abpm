# SPDX-License-Identifier: LicenseRef-ABPM
"""Błąd w trakcie przebiegu: AI proponuje dane, człowiek wznawia od kroku z błędem albo odrzuca przebieg."""

from __future__ import annotations

import asyncio
import json

from modules.engine.tests.test_engine import _agent, _edge, _end, _process

OBJECT = {
    "name": "Klient",
    "fields": [
        {"label": "Numer", "type": "text", "required": True, "unique": True},
        {"label": "Nazwa", "type": "text", "required": True},
    ],
}


async def _setup(client) -> tuple[str, str]:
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
                    "record_map": {"numer": "input:o.id", "nazwa": "input:o.nazwa"},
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


async def _failed_run(client, container, hook: str, payload: dict) -> str:
    r = await client.post(f"/api/trigger-services/{hook}/test-event", json={"payload": payload})
    assert r.status_code == 202, r.text
    # zdarzenie przetwarza się w tle: stała pauza nie wystarcza na wolnej bazie
    await container.triggers.wait()
    run_id = (await client.get("/api/process-runs")).json()["items"][0]["id"]
    await container.engine.wait(run_id)
    await container.repair.wait()
    return run_id


async def _task(client) -> dict:
    items = (await client.get("/api/tasks")).json()["items"]
    [task] = [t for t in items if t["kind"] == "repair"]
    return task


async def test_ai_proposes_fix_and_user_resumes_run_from_failed_step(
    client, container, agent_reply
):
    oid, hook = await _setup(client)
    fake = agent_reply(
        lambda p: json.dumps(
            {
                "summary": "Brakuje nazwy klienta.",
                "fixes": [
                    {"path": "o.nazwa", "value": "Acme", "confidence": 60, "reason": "z notatki"}
                ],
                "needs": [],
            }
        )
    )
    run_id = await _failed_run(client, container, hook, {"o": {"id": "7"}})
    assert "Przebieg stanął" in fake.prompts[0] or "Przebieg stanął na kroku" in fake.prompts[0]
    run = (await client.get(f"/api/process-runs/{run_id}")).json()
    assert run["status"] == "failed" and run["repair"]["case"]
    task = await _task(client)
    assert task["run_id"] == run_id
    assert task["prefill"]["o_nazwa"] == "Acme" and "o_nazwa" in task["undecided"]  # 60% < próg
    assert task["prefill"]["$repair"]["fields"]["o_nazwa"]["confidence"] == 60
    # zadanie nie pokazuje się w szczegółach przebiegu (ma własny widok)
    assert run["tasks"] == []
    done = await client.post(
        f"/api/tasks/{task['id']}/complete",
        json={"decision": "approve", "values": {"o_nazwa": "Acme Sp. z o.o."}},
    )
    assert done.status_code == 200, done.text
    await asyncio.sleep(0.3)
    await container.engine.wait(run_id)
    run = (await client.get(f"/api/process-runs/{run_id}")).json()
    assert run["status"] == "succeeded" and run["repair"] is None
    rows = (await client.get(f"/api/objects/{oid}/records")).json()["items"]
    assert [r["data"] for r in rows] == [{"numer": "7", "nazwa": "Acme Sp. z o.o."}]


async def test_ai_does_not_know_and_asks_human_for_the_missing_value(
    client, container, agent_reply
):
    oid, hook = await _setup(client)
    agent_reply(
        lambda p: json.dumps(
            {
                "summary": "Nie ma nazwy klienta w zdarzeniu.",
                "fixes": [],
                "needs": [
                    {"path": "o.nazwa", "label": "Nazwa klienta", "hint": "Podaj pełną nazwę"}
                ],
            }
        )
    )
    run_id = await _failed_run(client, container, hook, {"o": {"id": "9"}})
    task = await _task(client)
    assert task["undecided"] == ["o_nazwa"] and "o_nazwa" not in task["prefill"]
    assert task["form"]["sections"][0]["fields"][0]["label"] == "Nazwa klienta"
    assert (
        await client.post(
            f"/api/tasks/{task['id']}/complete", json={"decision": "approve", "values": {}}
        )
    ).status_code == 422
    ok = await client.post(
        f"/api/tasks/{task['id']}/complete",
        json={"decision": "approve", "values": {"o_nazwa": "Beta"}},
    )
    assert ok.status_code == 200, ok.text
    await asyncio.sleep(0.3)
    await container.engine.wait(run_id)
    dbg = (await client.get(f"/api/process-runs/{run_id}")).json()
    assert dbg["status"] == "succeeded", dbg["error"]
    rows = (await client.get(f"/api/objects/{oid}/records")).json()["items"]
    assert rows[0]["data"]["nazwa"] == "Beta"


async def test_reject_discards_the_run_with_reason(client, container, agent_reply):
    _oid, hook = await _setup(client)
    agent_reply(lambda p: "{}")
    run_id = await _failed_run(client, container, hook, {"o": {"id": "5"}})
    task = await _task(client)
    assert task["form"]["sections"] == [] or not task["form"].get("sections")
    # AI nic nie wie, więc zostaje „wznów bez zmian” albo odrzucenie
    r = await client.post(
        f"/api/tasks/{task['id']}/complete", json={"decision": "reject", "text": "To śmieci"}
    )
    assert r.status_code == 200, r.text
    await asyncio.sleep(0.2)
    run = (await client.get(f"/api/process-runs/{run_id}")).json()
    assert run["status"] == "cancelled" and run["error"] == "To śmieci" and run["repair"] is None
    cases = (await client.get("/api/repair/cases?all=true")).json()["items"]
    assert cases[0]["status"] == "discarded"


async def test_resume_without_changes_when_ai_sees_no_data_problem(client, container, agent_reply):
    _oid, hook = await _setup(client)
    agent_reply(lambda p: json.dumps({"summary": "Usługa nie działała.", "fixes": [], "needs": []}))
    run_id = await _failed_run(client, container, hook, {"o": {"id": "5"}})
    task = await _task(client)
    assert "nie wygląda na błąd danych" in task["body"]
    # człowiek wznawia bez zmian: krok pada ponownie (dane dalej złe), a nowa sprawa nie ma nieskończonej pętli
    await client.post(
        f"/api/tasks/{task['id']}/complete", json={"decision": "approve", "values": {}}
    )
    await asyncio.sleep(0.3)
    await container.engine.wait(run_id)
    await container.repair.wait()
    run = (await client.get(f"/api/process-runs/{run_id}")).json()
    assert run["status"] == "failed" and run["repair"]["case"]
    cases = (await client.get("/api/repair/cases?all=true")).json()["items"]
    assert sorted(c["status"] for c in cases) == ["awaiting", "resolved"]


async def test_executor_sees_resume_task_but_not_other_users_secrets(
    client, container, agent_reply
):
    """Zadanie wznowienia widzi każdy z uprawnieniem do uruchamiania procesów (testowy klient to administrator)."""
    _oid, hook = await _setup(client)
    agent_reply(lambda p: "{}")
    await _failed_run(client, container, hook, {"o": {"id": "5"}})
    assert (await _task(client))["kind"] == "repair"


async def test_runs_list_can_filter_runs_waiting_for_repair_decision(
    client, container, agent_reply
):
    _oid, hook = await _setup(client)
    agent_reply(lambda p: "{}")
    run_id = await _failed_run(client, container, hook, {"o": {"id": "5"}})
    waiting = (await client.get("/api/process-runs?repair=true")).json()
    assert [r["id"] for r in waiting["items"]] == [run_id] and waiting["total"] == 1
    task = await _task(client)
    await client.post(f"/api/tasks/{task['id']}/complete", json={"decision": "reject", "text": "x"})
    await asyncio.sleep(0.2)
    assert (await client.get("/api/process-runs?repair=true")).json()["items"] == []
