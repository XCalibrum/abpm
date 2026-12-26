# SPDX-License-Identifier: LicenseRef-ABPM
"""Krok „Wywołaj usługę” z poczekalnią: proces czeka na skutek, wznawia go poczekalnia, a zatrzymanie to błąd kroku."""

# ruff: noqa: F401, F811  (fixture agent_reply importowany z test_engine)

from __future__ import annotations

import asyncio
import json
from datetime import timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import select, update

from app.core.db import utcnow
from app.core.outbound import HttpFactory
from modules import identity
from modules.effects import Effect
from modules.engine import ProcessRun
from modules.engine.structured import collect_tools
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
from modules.engine.tests.test_parallel import _ack, _branches, _by_title, _settle
from modules.engine.tests.test_parallel_locks import (
    _go,
    _locks,
    _object,
    _open_task,
    _record,
    _records,
    _save,
    _two,
)
from modules.identity import User
from modules.processes import Process
from modules.runtime import AgentRun, RunEvent
from modules.services import Service


class Bank:
    def __init__(self) -> None:
        self.bodies: list[dict] = []
        self.status = 201
        self.error: Exception | None = None

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.bodies.append(json.loads(request.content or b"{}"))
        if self.error is not None:
            raise self.error
        return httpx.Response(self.status, json={"numer": "P-7"})


@pytest.fixture
async def bank(client, container) -> tuple[Bank, str]:
    fake = Bank()
    container.services.http = HttpFactory(transport=httpx.MockTransport(fake.handle))
    r = await client.post(
        "/api/services", json={"name": "Bank", "base_url": "https://bank.example.com"}
    )
    sid = r.json()["id"]
    r = await client.post(
        f"/api/services/{sid}/operations",
        json={
            "name": "transfer",
            "operation": {
                "title": "Przelew",
                "method": "POST",
                "path": "/transfers",
                "body_schema": {
                    "type": "object",
                    "properties": {"kwota": {"type": "string"}},
                },
                "effect_class": "irreversible",
                "hold_minutes": 5,
            },
        },
    )
    assert r.status_code in (200, 201), r.text
    return fake, sid


def _transfer(service_id: str, sid: str = "przelew", **extra: Any) -> dict:
    return {
        "id": sid,
        "pool": "system",
        "kind": "service_call",
        "title": sid.capitalize(),
        "service_id": service_id,
        "service_operation": "transfer",
        "call_params": {"body.kwota": f"const:{sid}"},
        **extra,
    }


def _spec(agent: str, service_id: str, *, error_edge: bool = False, **extra: Any) -> dict:
    steps = [
        _transfer(service_id, **extra),
        _task("raport", instructions="Podaj numer przelewu"),
        _end(),
    ]
    edges = [_edge(1, "przelew", "raport"), _edge(2, "raport", "end")]
    if error_edge:
        steps.append({"id": "blad", "pool": "a", "kind": "end", "title": "Błąd"})
        edges.append({"id": "e9", "source": "przelew", "target": "blad", "kind": "error"})
    return {
        "name": "Przelew z poczekalnią",
        "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
        "steps": steps,
        "edges": edges,
        "start": "przelew",
    }


@pytest.fixture
async def waiting(client, container, agent_reply, bank):
    """Proces, którego przelew czeka w poczekalni."""
    agent_reply(lambda p: "raport gotowy")
    pid = await _process(client, _spec(await _agent(client, "Księgowy"), bank[1]))
    return pid, await _start(client, container, pid)


async def _effects(container) -> list[Effect]:
    async with container.db.sessionmaker() as s:
        return list(await s.scalars(select(Effect).order_by(Effect.started_at)))


async def _release(container) -> None:
    async with container.db.sessionmaker() as s:
        await s.execute(
            update(Effect)
            .where(Effect.outcome == "waiting")
            .values(send_at=utcnow() - timedelta(seconds=1))
        )
        await s.commit()
    await container.waiting.release_due()
    await container.waiting.drain()
    await _settle(container)


def _step(run: dict, sid: str = "przelew") -> dict:
    return next(s for s in run["steps"] if s["step_id"] == sid)


async def test_process_waits_and_the_waiting_room_resumes_it(client, container, bank, waiting):
    fake, _sid = bank
    _pid, run_id = waiting
    run = await _run(client, run_id)
    assert (run["status"], run["waiting_effect"]) == ("waiting_time", True)
    [e] = await _effects(container)
    step = _step(run)
    assert step["status"] == "waiting" and e.id[:8] in step["note"]
    assert await container.engine.tick() == 0  # zegar silnika go nie budzi
    assert fake.bodies == []
    await _release(container)
    run = await _run(client, run_id)
    assert (run["status"], run["waiting_effect"]) == ("succeeded", False), run
    assert "P-7" in _step(run)["output"] and fake.bodies == [{"kwota": "przelew"}]
    [e] = await _effects(container)
    assert (e.outcome, e.payload, e.result) == ("done", None, None)  # odpowiedź przejął krok


async def test_stop_is_a_step_error_and_resume_waits_again(client, container, bank, waiting):
    fake, _sid = bank
    _pid, run_id = waiting
    [e] = await _effects(container)
    assert (await client.post(f"/api/effects/{e.id}/stop")).status_code == 200
    await _settle(container)
    run = await _run(client, run_id)
    assert run["status"] == "failed" and "Zatrzymano w poczekalni" in run["error"]
    assert _step(run)["status"] == "failed" and fake.bodies == []
    r = await client.post(f"/api/process-runs/{run_id}/resume", json={})
    assert r.status_code == 200, r.text
    await _settle(container)
    assert [e.outcome for e in await _effects(container)] == ["stopped", "waiting"]
    await _release(container)
    assert (await _run(client, run_id))["status"] == "succeeded" and len(fake.bodies) == 1


async def test_stop_takes_the_error_path(client, container, agent_reply, bank):
    agent_reply(lambda p: "ok")
    spec = _spec(await _agent(client, "Księgowy"), bank[1], error_edge=True)
    run_id = await _start(client, container, await _process(client, spec))
    [e] = await _effects(container)
    await client.post(f"/api/effects/{e.id}/stop")
    await _settle(container)
    run = await _run(client, run_id)
    assert run["status"] == "succeeded" and _step(run)["status"] == "failed"
    assert [s["step_id"] for s in run["steps"]] == ["przelew", "blad"] and bank[0].bodies == []


async def test_step_exception_sends_at_once(client, container, agent_reply, bank):
    agent_reply(lambda p: "ok")
    spec = _spec(await _agent(client, "Księgowy"), bank[1], skip_hold=True)
    run_id = await _start(client, container, await _process(client, spec))
    await _settle(container)
    assert (await _run(client, run_id))["status"] == "succeeded" and len(bank[0].bodies) == 1
    assert [(e.outcome, e.held) for e in await _effects(container)] == [("done", False)]


@pytest.mark.parametrize("happened", [True, False])
async def test_uncertain_result_waits_for_a_human(client, container, bank, waiting, happened):
    fake, _sid = bank
    fake.error = httpx.ReadTimeout("wolno")
    _pid, run_id = waiting
    await _release(container)
    run = await _run(client, run_id)
    assert run["status"] == "waiting_human" and "Wynik niepewny" in _step(run)["note"], run
    [e] = await _effects(container)
    await container.waiting.sweep()  # obieg porządkowy niczego nie przesądza
    await _settle(container)
    assert (await _run(client, run_id))["status"] == "waiting_human"
    r = await client.post(f"/api/effects/{e.id}/resolve", json={"happened": happened})
    assert r.status_code == 200, r.text
    await _settle(container)
    run = await _run(client, run_id)
    assert run["status"] == ("succeeded" if happened else "failed"), run
    assert len(fake.bodies) == 1


async def test_refusal_fails_the_step_without_asking(client, container, bank, waiting):
    bank[0].status = 409
    await _release(container)
    run = await _run(client, waiting[1])
    assert run["status"] == "failed" and "409" in _step(run)["note"]


# --- restart ---------------------------------------------------------------------------------------------------


async def _abandon(container, run_id: str) -> None:
    async with container.db.sessionmaker() as s:
        await s.execute(
            update(ProcessRun)
            .where(ProcessRun.id == run_id)
            .values(
                status="running",
                owner_node="zmarly-wezel",
                lease_until=utcnow() - timedelta(seconds=1),
            )
        )
        await s.commit()


async def test_crash_right_after_holding_does_not_hold_twice(client, container, bank, waiting):
    _pid, run_id = waiting
    await _abandon(container, run_id)
    assert await container.engine.recover(startup=False) == 1
    await _settle(container)
    assert [e.outcome for e in await _effects(container)] == ["waiting"]
    assert (await _run(client, run_id))["status"] == "waiting_time"
    await _release(container)
    assert (await _run(client, run_id))["status"] == "succeeded" and len(bank[0].bodies) == 1


async def test_crash_right_before_holding_holds_once(client, container, bank, waiting):
    _pid, run_id = waiting
    async with container.db.sessionmaker() as s:
        await s.delete((await s.scalars(select(Effect))).one())
        await s.commit()
    await _abandon(container, run_id)
    assert await container.engine.recover(startup=False) == 1
    await _settle(container)
    assert [e.outcome for e in await _effects(container)] == ["waiting"]
    await _release(container)
    assert (await _run(client, run_id))["status"] == "succeeded" and len(bank[0].bodies) == 1


async def test_lost_wake_up_is_repeated_by_the_sweep(client, container, bank, waiting):
    """Skutek wyszedł, a węzeł zginął, zanim obudził przebieg."""
    wake, container.waiting.wake = container.waiting.wake, None
    await _release(container)
    assert (await _run(client, waiting[1]))["status"] == "waiting_time"
    container.waiting.wake = wake
    await container.waiting.sweep()
    await _settle(container)
    run = await _run(client, waiting[1])
    assert run["status"] == "succeeded" and "P-7" in _step(run)["output"]
    assert len(bank[0].bodies) == 1


# --- przerwanie, gałęzie i blokady -----------------------------------------------------------------------------


async def test_cancel_stops_the_effect_in_the_same_moment(client, container, bank, waiting):
    _pid, run_id = waiting
    assert (await client.post(f"/api/process-runs/{run_id}/cancel")).status_code == 200
    [e] = await _effects(container)
    assert (e.outcome, e.payload) == ("stopped", None)
    await _release(container)
    assert bank[0].bodies == [] and (await _run(client, run_id))["status"] == "cancelled"


async def test_cancel_racing_with_sending_is_consistent(client, container, agent_reply, bank):
    agent_reply(lambda p: "ok")
    pid = await _process(client, _spec(await _agent(client, "Księgowy"), bank[1]))
    for _ in range(8):
        run_id = await _start(client, container, pid)
        before = len(bank[0].bodies)
        cancel, _ = await asyncio.gather(
            client.post(f"/api/process-runs/{run_id}/cancel"), _release(container)
        )
        await _settle(container)
        e = (await _effects(container))[-1]
        sent = len(bank[0].bodies) - before
        assert (e.outcome, sent) in (("stopped", 0), ("done", 1)), (e.outcome, sent)
        if cancel.status_code == 200:
            assert (await _run(client, run_id))["status"] == "cancelled"


async def test_branches_each_wait_and_join(client, container, agent_reply, bank):
    fake, sid = bank
    agent_reply(_by_title)
    spec = _two(
        await _agent(client, "Analityk"), [_transfer(sid, "jeden")], [_transfer(sid, "dwa")]
    )
    run_id = await _go(client, container, spec)
    assert {b.status for b in await _branches(container, run_id)} == {"waiting_time"}
    page = (await client.get(f"/api/process-runs/{run_id}/effects")).json()
    assert page["waiting"] == 2
    await _release(container)
    assert (await _run(client, run_id))["status"] == "succeeded"
    assert sorted(b["kwota"] for b in fake.bodies) == ["dwa", "jeden"]


async def test_failed_branch_stops_its_sisters_effect(client, container, agent_reply, bank):
    agent_reply(lambda p: "FAIL zepsute" if "„Lewa”" in p else "ok")
    spec = _two(
        await _agent(client, "Analityk"), [_transfer(bank[1])], [_ack("czekaj"), _task("lewa")]
    )
    run_id = await _go(client, container, spec)
    task = await _open_task(client)
    await client.post(f"/api/tasks/{task['id']}/complete", json={})
    await _settle(container)
    assert (await _run(client, run_id))["status"] == "failed"
    assert [e.outcome for e in await _effects(container)] == ["stopped"]
    await _release(container)
    assert bank[0].bodies == []


async def test_locked_records_are_released_after_waiting(client, container, agent_reply, bank):
    """Gałąź trzyma blokadę rekordu i czeka w poczekalni. Siostra i obcy proces czekają na ten rekord, a po
    wyjściu skutku wszystko kończy się bez zakleszczenia."""
    agent_reply(_by_title)
    agent = await _agent(client, "Analityk")
    oid = await _object(client)
    await _record(client, oid, "1", "start")
    spec = _two(
        agent,
        [_save("zapis", oid, "1", "a"), _transfer(bank[1])],
        [_ack("potem"), _save("drugi", oid, "1", "b")],
        transaction=True,
    )
    run_id = await _go(client, container, spec)
    task = await _open_task(client)
    await client.post(f"/api/tasks/{task['id']}/complete", json={})
    await _settle(container)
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
    assert (await _run(client, second))["status"] == "waiting_time"
    await _release(container)
    assert (await _run(client, run_id))["status"] == "succeeded"
    assert (await _run(client, second))["status"] == "succeeded"
    assert (await _records(client, oid))["1"] == "od-obcego"
    assert await _locks(container) == (0, 0)


async def test_stop_in_a_transaction_rolls_back_records(client, container, agent_reply, bank):
    agent_reply(_by_title)
    agent = await _agent(client, "Analityk")
    oid = await _object(client)
    await _record(client, oid, "1", "start")
    spec = _two(
        agent,
        [_save("zapis", oid, "1", "a"), _transfer(bank[1])],
        [_ack("potem")],
        transaction=True,
    )
    run_id = await _go(client, container, spec)
    [e] = await _effects(container)
    assert (await client.post(f"/api/effects/{e.id}/stop")).status_code == 200
    await _settle(container)
    assert (await _run(client, run_id))["status"] == "failed"
    assert (await _records(client, oid))["1"] == "start"
    assert await _locks(container) == (0, 0)


# --- uprawnienia i agent ---------------------------------------------------------------------------------------


async def test_service_hidden_from_the_process_owner_is_not_called(
    client, container, bank, waiting
):
    """Usługa stała się prywatną usługą kogoś innego w czasie czekania."""
    async with container.db.sessionmaker() as s:
        ola = await identity.service.create_user(s, "ola", "Ola", ["executor"])
        jan = await identity.service.create_user(s, "jan", "Jan", ["executor"])
        await s.execute(update(Process).values(owner_id=ola.id))
        await s.execute(
            update(Service)
            .where(Service.id == bank[1])
            .values(owner_id=jan.id, visibility="private")
        )
        await s.commit()
    await _release(container)
    run = await _run(client, waiting[1])
    assert run["status"] == "failed" and bank[0].bodies == []
    assert [e.outcome for e in await _effects(container)] == ["unsent"]


async def test_held_call_of_an_agent_is_not_a_success_for_gates(client, container):
    agent = await _agent(client, "Kupiec")
    async with container.db.sessionmaker() as s:
        run = AgentRun(
            agent_id=agent,
            agent_version=1,
            prompt="x",
            workdir="w",
            session_id="s",
            status="succeeded",
            owner_id=(await s.scalars(select(User.id))).first(),
        )
        s.add(run)
        await s.flush()
        text = json.dumps(
            {"status": "held", "held": {"id": "e", "number": "e"}, "message": "czeka"}
        )
        s.add_all(
            [
                RunEvent(
                    run_id=run.id,
                    seq=1,
                    kind="tool_use",
                    data={"id": "t", "name": "mcp__abpm__bank__transfer", "input": {}},
                ),
                RunEvent(
                    run_id=run.id,
                    seq=2,
                    kind="tool_result",
                    data={"tool_use_id": "t", "text": text},
                ),
            ]
        )
        await s.flush()
        [call] = await collect_tools(s, run.id)
    assert (call["status"], call["ok"]) == ("held", False)
