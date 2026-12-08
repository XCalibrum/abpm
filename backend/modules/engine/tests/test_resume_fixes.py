# SPDX-License-Identifier: LicenseRef-ABPM
"""Wznowienie przebiegu od kroku z błędem z poprawionymi danymi (asystent napraw, faza A)."""

from __future__ import annotations

import asyncio

from app.core.errors import DomainError
from modules.engine.models import ProcessRun
from modules.engine.tests.test_engine import _agent, _edge, _end, _process

OBJECT = {
    "name": "Klient",
    "fields": [
        {"label": "Numer", "type": "text", "required": True, "unique": True},
        {"label": "Nazwa", "type": "text", "required": True},
    ],
}


async def _setup(client) -> tuple[str, str, dict]:
    oid = (await client.post("/api/objects", json=OBJECT)).json()["id"]
    await client.post(f"/api/objects/{oid}/publish", json={})
    agent = await _agent(client, "Agent")
    spec = {
        "name": "Przyjęcie",
        "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
        "steps": [
            {
                "id": "pierwszy",
                "pool": "system",
                "kind": "object_save",
                "title": "Numer",
                "object_id": oid,
                "record_map": {"numer": "input:o.id", "nazwa": "input:o.nazwa"},
            },
            {
                "id": "drugi",
                "pool": "system",
                "kind": "object_save",
                "title": "Drugi",
                "object_id": oid,
                "record_map": {"numer": "tpl:{input:o.id}-2", "nazwa": "input:o.nazwa"},
            },
            _end(),
        ],
        "edges": [_edge(1, "pierwszy", "drugi"), _edge(2, "drugi", "end")],
        "start": "pierwszy",
        "trigger": {"kind": "event", "event": "dane"},
    }
    await _process(client, spec)
    hook = (
        await client.post(
            "/api/trigger-services",
            json={"name": "Hook", "kind": "webhook", "event_name": "dane"},
        )
    ).json()
    return oid, hook["id"], spec


async def _send(client, container, hook: str, payload: dict) -> str:
    r = await client.post(f"/api/trigger-services/{hook}/test-event", json={"payload": payload})
    assert r.status_code == 202, r.text
    await asyncio.sleep(0.3)
    await container.triggers.retry_pending()
    runs = (await client.get("/api/process-runs")).json()["items"]
    run_id = runs[0]["id"]
    await container.engine.wait(run_id)
    return run_id


async def _records(client, oid: str) -> list[dict]:
    return (await client.get(f"/api/objects/{oid}/records?sort=numer")).json()["items"]


async def test_resume_with_fixes_continues_from_failed_step_without_repeating_earlier_ones(
    client, container
):
    oid, hook, _spec = await _setup(client)
    run_id = await _send(
        client, container, hook, {"o": {"id": "7"}}
    )  # brak nazwy: pada już pierwszy krok
    run = (await client.get(f"/api/process-runs/{run_id}")).json()
    assert run["status"] == "failed" and run["current_step"] == "pierwszy"
    r = await client.post(
        f"/api/process-runs/{run_id}/resume",
        json={"fixes": {"o.nazwa": "Acme"}, "note": "Nazwa z zamówienia"},
    )
    assert r.status_code == 200, r.text
    await container.engine.wait(run_id)
    run = (await client.get(f"/api/process-runs/{run_id}")).json()
    assert run["status"] == "succeeded", run
    assert [x["data"] for x in await _records(client, oid)] == [
        {"numer": "7", "nazwa": "Acme"},
        {"numer": "7-2", "nazwa": "Acme"},
    ]


async def test_resume_from_later_step_keeps_results_of_done_steps(client, container):
    """Pierwszy krok się udał, drugi pada na danych: wznowienie nie zapisuje rekordu pierwszego po raz drugi."""
    oid, hook, _spec = await _setup(client)
    run_id = await _send(client, container, hook, {"o": {"id": "7", "nazwa": "Acme"}})
    assert (await client.get(f"/api/process-runs/{run_id}")).json()["status"] == "succeeded"
    # drugi przebieg: ten sam numer, więc pierwszy krok zgłasza duplikat unikalnego pola
    await client.post(f"/api/process-runs/{run_id}/retry")
    await asyncio.sleep(0.3)
    runs = (await client.get("/api/process-runs")).json()["items"]
    failed = next(x for x in runs if x["id"] != run_id)
    await container.engine.wait(failed["id"])
    run = (await client.get(f"/api/process-runs/{failed['id']}")).json()
    assert run["status"] == "failed", run
    before = len(await _records(client, oid))
    r = await client.post(f"/api/process-runs/{failed['id']}/resume", json={"fixes": {"o.id": "8"}})
    assert r.status_code == 200, r.text
    await container.engine.wait(failed["id"])
    run = (await client.get(f"/api/process-runs/{failed['id']}")).json()
    assert run["status"] == "succeeded", run
    assert len(await _records(client, oid)) == before + 2


async def test_discard_marks_failed_run_as_cancelled_with_reason(client, container):
    _oid, hook, _spec = await _setup(client)
    run_id = await _send(client, container, hook, {"o": {"id": "7"}})
    r = await client.post(f"/api/process-runs/{run_id}/discard", json={"reason": "Dane testowe"})
    assert r.status_code == 200, r.text
    run = r.json()
    assert run["status"] == "cancelled" and run["error"] == "Dane testowe"
    assert (await client.post(f"/api/process-runs/{run_id}/discard")).status_code == 409


async def test_repair_resumes_are_limited(client, container):
    from modules.engine.service import MAX_REPAIR_RESUMES

    _oid, hook, _spec = await _setup(client)
    run_id = await _send(client, container, hook, {"o": {"id": "7"}})
    async with container.db.sessionmaker() as s:
        run = await s.get(ProcessRun, run_id)
        assert run is not None
        run.state = {**run.state, "repair_resumes": MAX_REPAIR_RESUMES}
        await s.commit()
        from modules.engine.service import system_actor

        try:
            await container.engine.resume_run(s, system_actor(run.owner_id), run_id, via="repair")
        except DomainError as exc:
            assert getattr(exc, "code", "") == "engine.too_many_resumes"
        else:
            raise AssertionError("limit wznowień nie zadziałał")
