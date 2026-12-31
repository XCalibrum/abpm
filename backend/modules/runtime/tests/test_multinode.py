# SPDX-License-Identifier: LicenseRef-ABPM
"""Wielowęzłowość uruchomień agentów (ADR-005): przejmowanie porzuconych, przerwanie i podgląd z innego węzła."""

from __future__ import annotations

import asyncio
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import update

from app.core.db import utcnow
from modules.runtime import AgentRun, ClaudeCliRuntime
from modules.runtime.tests.test_runs import _agent

FAKE = Path(__file__).with_name("fake_claude.py")


@pytest.fixture
def fake_cli(container):
    container.runs.runtime = ClaudeCliRuntime([sys.executable, str(FAKE)])
    return container.runs


async def _start_sleeping(client, runs) -> str:
    agent = await _agent(client)
    r = await client.post("/api/runs", json={"agent_id": agent, "prompt": "SLEEP długo"})
    run_id = r.json()["id"]
    for _ in range(100):
        if (await client.get(f"/api/runs/{run_id}")).json()["status"] == "running":
            # status widać chwilę przed tym, jak zadanie sięgnie po swój sygnał przerwania, a testy go zabierają
            await asyncio.sleep(0.3)
            return run_id
        await asyncio.sleep(0.05)
    raise AssertionError("przebieg nie wystartował")


async def test_recover_fails_only_runs_with_expired_lease(client, container, fake_cli):
    run_id = await _start_sleeping(client, fake_cli)
    sm = container.db.sessionmaker
    assert await fake_cli.recover() == 0  # ma ważną dzierżawę (węzeł żyje)
    async with sm() as s:
        await s.execute(
            update(AgentRun)
            .where(AgentRun.id == run_id)
            .values(lease_until=utcnow() - timedelta(seconds=1), owner_node="martwy")
        )
        await s.commit()
    assert await fake_cli.recover() == 1
    run = (await client.get(f"/api/runs/{run_id}")).json()
    assert run["status"] == "failed"
    await fake_cli.cancel(run_id)  # sprzątanie lokalnego procesu atrapy
    await asyncio.wait_for(fake_cli.wait(run_id), timeout=15)


async def test_leader_keeps_failing_runs_abandoned_later(client, container, fake_cli, monkeypatch):
    """Węzeł niebędący liderem ginie po objęciu pracy w tle przez lidera: jego przebieg kończy pętla lidera."""
    from modules.runtime import manager

    monkeypatch.setattr(manager, "RENEW_SECONDS", 0.05)
    run_id = await _start_sleeping(client, fake_cli)
    loop = asyncio.create_task(fake_cli.recover_loop())
    try:
        await asyncio.sleep(0.2)
        assert (await client.get(f"/api/runs/{run_id}")).json()["status"] == "running"
        async with container.db.sessionmaker() as s:
            await s.execute(
                update(AgentRun)
                .where(AgentRun.id == run_id)
                .values(lease_until=utcnow() - timedelta(seconds=1), owner_node="martwy")
            )
            await s.commit()
        for _ in range(100):
            if (await client.get(f"/api/runs/{run_id}")).json()["status"] == "failed":
                break
            await asyncio.sleep(0.05)
        assert (await client.get(f"/api/runs/{run_id}")).json()["status"] == "failed"
    finally:
        loop.cancel()
        # przebieg ma już status „failed”, więc proces atrapy przerywamy zdarzeniem tego węzła
        event = fake_cli._cancel.get(run_id)
        if event is not None:
            event.set()
        await asyncio.wait_for(fake_cli.wait(run_id), timeout=15)


async def test_cancel_from_another_node_goes_through_the_database(client, container, fake_cli):
    run_id = await _start_sleeping(client, fake_cli)
    task = fake_cli._tasks.pop(run_id)  # ten węzeł „nie prowadzi” przebiegu
    event = fake_cli._cancel.pop(run_id)
    assert (await client.post(f"/api/runs/{run_id}/cancel")).status_code == 202
    async with container.db.sessionmaker() as s:
        row = await s.get(AgentRun, run_id)
        assert row is not None and row.cancel_requested is True
    fake_cli._tasks[run_id], fake_cli._cancel[run_id] = task, event  # węzeł-właściciel
    await fake_cli.renew_leases()
    await asyncio.wait_for(fake_cli.wait(run_id), timeout=15)
    run = (await client.get(f"/api/runs/{run_id}")).json()
    assert run["status"] == "cancelled"
    assert (await client.post(f"/api/runs/{run_id}/cancel")).status_code == 409


async def test_stream_on_another_node_follows_the_database(client, container, fake_cli):
    run_id = await _start_sleeping(client, fake_cli)
    task = fake_cli._tasks.pop(run_id)
    event = fake_cli._cancel[run_id]
    seen: list[str] = []

    async def watch() -> None:
        async for item in fake_cli.stream(run_id):
            seen.append(item.get("kind", ""))

    watcher = asyncio.create_task(watch())
    await asyncio.sleep(1.5)
    assert not watcher.done()  # przebieg trwa, widz czeka na zmiany w bazie
    event.set()  # przerwanie przez właściciela
    await asyncio.wait_for(task, timeout=15)
    await asyncio.wait_for(watcher, timeout=10)
    assert seen[-1] == "status"
    assert "session" in seen or len(seen) >= 1
