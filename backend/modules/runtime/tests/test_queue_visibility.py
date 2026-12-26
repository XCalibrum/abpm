# SPDX-License-Identifier: LicenseRef-ABPM
"""Kolejka zadań agentów: widoczność liczy się przed limitem listy."""

from __future__ import annotations

from datetime import timedelta

from modules import identity
from modules.runtime import router as runs_router
from modules.runtime.tests.test_activity import _run


async def test_queue_keeps_own_finished_runs_behind_newer_foreign_ones(
    client, container, monkeypatch
):
    monkeypatch.setattr(runs_router, "DONE_LIMIT", 2)
    agent = (await client.post("/api/agents", json={"name": "Wspólny", "role": "Analityk"})).json()
    hidden = (
        await client.post("/api/agents", json={"name": "Prywatny", "role": "Analityk"})
    ).json()
    other = (
        await client.post("/api/users", json={"username": "ola", "roles": ["executor"]})
    ).json()
    async with container.db.sessionmaker() as s:
        owner = (await identity.resolve_principal(s)).user_id
        user = await s.get(identity.User, other["id"])
        assert user is not None
        viewer = await identity.principal_for(s, user)
        row = await s.get(runs_router.agents.Agent, agent["id"])
        assert row is not None
        row.visibility = "public"
        await s.commit()
    await _run(container, agent["id"], owner, "succeeded", age=timedelta(hours=2), took=1)
    for minutes in (5, 4, 3):
        await _run(
            container, hidden["id"], owner, "succeeded", age=timedelta(minutes=minutes), took=1
        )
    async with container.db.sessionmaker() as s:
        out = await runs_router.run_queue(me=viewer, s=s)
    assert [r["agent_id"] for r in out["done"]] == [agent["id"]]
