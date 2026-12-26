# SPDX-License-Identifier: LicenseRef-ABPM
"""Zachowanie przy dużej liczbie przebiegów: kolejka miejsc pracy i budzenie przez zegar."""

from __future__ import annotations

import asyncio
from datetime import timedelta

from sqlalchemy import update

from app.core.db import utcnow
from modules.engine import ProcessRun
from modules.engine.seats import Seat, released
from modules.engine.tests.test_engine import (
    _agent,
    _edge,
    _end,
    _process,
    _run,
    _start,
    _task,
)
from modules.engine.tests.test_parallel import _parallel, _settle

WAITING = {
    "name": "Czekanie hurtem",
    "pools": [{"id": "system", "system": True}],
    "steps": [
        {"id": "w", "pool": "system", "kind": "wait", "title": "Chwila", "wait_minutes": 5},
        _end("system"),
    ],
    "edges": [_edge(1, "w", "end")],
    "start": "w",
}


async def test_tick_wakes_many_runs_with_lease_and_limited_concurrency(
    client, container, monkeypatch
):
    pid = await _process(client, WAITING)
    ids = [await _start(client, container, pid) for _ in range(6)]
    async with container.db.sessionmaker() as s:
        await s.execute(
            update(ProcessRun)
            .where(ProcessRun.id.in_(ids))
            .values(wake_at=utcnow() - timedelta(seconds=1))
        )
        await s.commit()
    engine = container.engine
    engine._gate = asyncio.Semaphore(2)
    engine._woken_gate = asyncio.Semaphore(2)
    real, busy, peak = engine._drive_run, 0, 0
    leases: list[bool] = []

    async def counted(run_id: str) -> None:
        nonlocal busy, peak
        busy += 1
        peak = max(peak, busy)
        async with container.db.sessionmaker() as s:
            run = await s.get(ProcessRun, run_id)
            leases.append(run is not None and run.lease_until is not None)
        await real(run_id)
        busy -= 1

    monkeypatch.setattr(engine, "_drive_run", counted)
    assert await engine.tick() == 6
    for run_id in ids:
        await engine.wait(run_id)
    assert peak == 2 and leases == [True] * 6
    for run_id in ids:
        assert (await _run(client, run_id))["status"] == "succeeded"


async def test_seat_is_given_back_while_waiting_and_after_cancel():
    gate = asyncio.Semaphore(1)
    order: list[str] = []
    agent = asyncio.Event()

    async def long_work() -> None:
        async with Seat((gate,)):
            async with released():
                order.append("czeka na agenta")
                await agent.wait()
            order.append("wrocil")

    async def short_work() -> None:
        async with Seat((gate,)):
            order.append("inny")

    first = asyncio.create_task(long_work())
    await asyncio.sleep(0)
    await asyncio.wait_for(short_work(), 1)
    agent.set()
    await first
    assert order == ["czeka na agenta", "inny", "wrocil"]
    agent.clear()
    cancelled = asyncio.create_task(long_work())
    await asyncio.sleep(0)
    cancelled.cancel()
    await asyncio.gather(cancelled, return_exceptions=True)
    assert not gate.locked()


async def test_branch_waiting_for_agent_slot_gives_up_its_seat(
    client, container, monkeypatch, agent_reply
):
    """Gałąź czekająca na miejsce dla agenta nie może blokować tej, która agenta skończyła."""
    agent_reply(lambda _prompt: "gotowe")
    agent = await _agent(client, "Analityk")
    pid = await _process(client, _parallel(agent, _task("lewa"), _task("prawa")))
    engine = container.engine
    engine._gate = asyncio.Semaphore(1)
    slot = asyncio.Semaphore(1)

    async def one_slot(root_id: str | None) -> asyncio.Semaphore:
        return slot

    monkeypatch.setattr(engine, "_slot", one_slot)
    run_id = await _start(client, container, pid)
    await asyncio.wait_for(_settle(container), timeout=20)
    assert (await _run(client, run_id))["status"] == "succeeded"
