# SPDX-License-Identifier: LicenseRef-ABPM
"""Rozgałęzienie po restarcie serwera: porzucone gałęzie wznawiają się, a przebieg nadrzędny dociera do końca."""

# ruff: noqa: F401, F811  (fixture agent_reply importowany z test_engine)

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select

from app.core.db import utcnow
from modules.engine import ProcessRun
from modules.engine.tests.test_engine import _agent, _process, _run, _start, _task, agent_reply
from modules.engine.tests.test_parallel import _ack, _branches, _by_title, _parallel, _settle


async def test_abandoned_branch_is_recovered_and_parent_finishes(client, container, agent_reply):
    agent_reply(_by_title)
    agent = await _agent(client, "Analityk")
    pid = await _process(client, _parallel(agent, _task("lewa"), _task("prawa")))
    run_id = await _start(client, container, pid)
    await _settle(container)
    # stan jak po śmierci węzła w trakcie pracy gałęzi: gałąź „running” z wygasłą dzierżawą, rodzic czeka
    async with container.db.sessionmaker() as s:
        parent = await s.get(ProcessRun, run_id)
        assert parent is not None
        lewa = (await _branches(container, run_id))[0]
        row = await s.get(ProcessRun, lewa.id)
        assert row is not None
        row.status, row.finished_at, row.current_step = "running", None, "lewa"
        row.owner_node, row.lease_until = "martwy", utcnow() - timedelta(minutes=5)
        parent.status, parent.current_step, parent.finished_at = "waiting_time", "rozdziel", None
        state = dict(parent.state)
        fork = state["forks"]["rozdziel"]
        state["pending"] = {"phase": "fork", **fork}
        parent.state = state
        await s.commit()
    assert await container.engine.recover(startup=False) == 1
    await _settle(container)
    assert (await _run(client, run_id))["status"] == "succeeded"


async def test_branches_hold_their_own_leases(client, container, agent_reply):
    agent_reply(_by_title)
    agent = await _agent(client, "Analityk")
    pid = await _process(client, _parallel(agent, _ack("jeden"), _ack("dwa")))
    run_id = await _start(client, container, pid)
    await _settle(container)
    async with container.db.sessionmaker() as s:
        rows = list(await s.scalars(select(ProcessRun)))
    # czekający przebieg (główny i gałęzie) nie trzyma dzierżawy i nie jest przejmowany przez recover
    assert {r.owner_node for r in rows} == {None}
    assert await container.engine.recover(startup=True) == 0
    assert (await _run(client, run_id))["status"] == "waiting_time"
