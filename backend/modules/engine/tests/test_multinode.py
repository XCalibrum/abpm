# SPDX-License-Identifier: LicenseRef-ABPM
"""Wielowęzłowość silnika i wyboru lidera (ADR-005): dzierżawy, jedno obudzenie, przejęcie porzuconych."""

from __future__ import annotations

import asyncio
from datetime import timedelta

from sqlalchemy import update

from app.core import nodes
from app.core.db import utcnow
from modules.engine.models import ProcessRun
from modules.engine.tests.test_engine import _failing_then_ok, _run


async def test_leader_lease_is_exclusive_and_taken_over_after_expiry(container):
    sm = container.db.sessionmaker
    assert await nodes.try_acquire(sm, node_id="a") is True
    assert await nodes.try_acquire(sm, node_id="b") is False
    assert await nodes.try_acquire(sm, node_id="a") is True  # odnowienie
    async with sm() as s:
        await s.execute(update(nodes.NodeLease).values(until=utcnow() - timedelta(seconds=1)))
        await s.commit()
    assert await nodes.try_acquire(sm, node_id="b") is True  # dzierżawa wygasła
    assert await nodes.try_acquire(sm, node_id="a") is False
    await nodes.release(sm, node_id="b")
    assert await nodes.try_acquire(sm, node_id="a") is True  # oddana dzierżawa od razu wolna


async def test_two_nodes_ticking_wake_a_run_only_once(client, container, agent_reply):
    _fake, run_id = await _failing_then_ok(client, container, agent_reply)
    async with container.db.sessionmaker() as s:
        await s.execute(
            update(ProcessRun).values(
                status="waiting_time",
                wake_at=utcnow() - timedelta(seconds=1),
                error=None,
                finished_at=None,
            )
        )
        await s.commit()
    woken = await asyncio.gather(container.engine.tick(), container.engine.tick())
    assert sorted(woken) == [0, 1]
    await container.engine.wait(run_id)


async def test_run_led_by_a_live_node_is_not_taken_but_abandoned_one_is(
    client, container, agent_reply
):
    _fake, run_id = await _failing_then_ok(client, container, agent_reply)
    engine = container.engine
    engine.claim_attempts = 1
    sm = container.db.sessionmaker

    async def make(lease):
        async with sm() as s:
            await s.execute(
                update(ProcessRun).values(
                    status="running",
                    error=None,
                    finished_at=None,
                    owner_node="inny-wezel",
                    lease_until=lease,
                )
            )
            await s.commit()

    await make(utcnow() + timedelta(seconds=60))
    assert await engine.recover(startup=False) == 0  # prowadzi go żywy węzeł
    assert await engine._claim(run_id) is False
    engine.spawn(run_id)
    await engine.wait(run_id)
    assert (await _run(client, run_id))["status"] == "running"  # spawn bez dzierżawy nic nie zrobił

    await make(utcnow() - timedelta(seconds=1))  # węzeł zginął, dzierżawa wygasła
    assert await engine.recover(startup=False) == 1
    await engine.wait(run_id)
    assert (await _run(client, run_id))["status"] == "succeeded"
    async with sm() as s:
        row = await s.get(ProcessRun, run_id)
        assert row is not None and row.owner_node is None  # przebieg oddany po pracy
