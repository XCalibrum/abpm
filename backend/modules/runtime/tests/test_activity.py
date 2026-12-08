# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

from datetime import timedelta

from app.core.db import utcnow
from modules import identity
from modules.runtime import AgentRun


async def _run(
    container, agent_id: str, owner: str, status: str, *, age: timedelta, took: float | None = None
):
    now = utcnow()
    async with container.db.sessionmaker() as s:
        s.add(
            AgentRun(
                agent_id=agent_id,
                agent_version=1,
                status=status,
                prompt="x",
                workdir="w",
                session_id="s",
                owner_id=owner,
                created_at=now - age,
                started_at=now - age if took is not None else None,
                finished_at=now - age + timedelta(seconds=took) if took is not None else None,
            )
        )
        await s.commit()


async def test_activity_counts_running_queued_and_averages(client, container):
    agent = (
        await client.post("/api/agents", json={"name": "Pracownik", "role": "Analityk"})
    ).json()["id"]
    async with container.db.sessionmaker() as s:
        owner = (await identity.resolve_principal(s)).user_id
    await _run(container, agent, owner, "running", age=timedelta(minutes=1))
    await _run(container, agent, owner, "queued", age=timedelta(seconds=5))
    await _run(container, agent, owner, "queued", age=timedelta(seconds=3))
    await _run(container, agent, owner, "succeeded", age=timedelta(minutes=30), took=4)
    await _run(container, agent, owner, "succeeded", age=timedelta(hours=5), took=8)
    await _run(container, agent, owner, "succeeded", age=timedelta(days=3), took=100)
    out = (await client.get(f"/api/agents/{agent}/activity")).json()
    assert out["running"] == 1 and out["queued"] == 2
    assert out["last_hour"] == 4 and out["last_day"] == 5
    assert out["avg_ms"] == 6000 and out["limit"] >= 1


async def test_activity_of_other_users_private_agent_is_hidden(client, container):
    agent = (
        await client.post("/api/agents", json={"name": "Prywatny", "role": "Analityk"})
    ).json()["id"]
    other = (
        await client.post("/api/users", json={"username": "ola", "roles": ["executor"]})
    ).json()
    async with container.db.sessionmaker() as s:
        user = await s.get(identity.User, other["id"])
        assert user is not None
        client._transport.app.state.identity_stub_principal = await identity.principal_for(s, user)
    assert (await client.get(f"/api/agents/{agent}/activity")).status_code == 404


async def test_queue_lists_running_and_queued_in_fifo_order(client, container):
    agent = (
        await client.post("/api/agents", json={"name": "Kolejkowy", "role": "Analityk"})
    ).json()["id"]
    async with container.db.sessionmaker() as s:
        owner = (await identity.resolve_principal(s)).user_id
    await _run(container, agent, owner, "running", age=timedelta(minutes=2), took=0)
    await _run(container, agent, owner, "queued", age=timedelta(seconds=3))
    await _run(container, agent, owner, "queued", age=timedelta(seconds=30))
    await _run(container, agent, owner, "succeeded", age=timedelta(minutes=30), took=4)
    out = (await client.get("/api/runs/queue")).json()
    assert out["running_total"] == 1 and out["queued_total"] == 2 and out["limit"] >= 1
    assert [q["position"] for q in out["queued"]] == [1, 2]
    assert out["queued"][0]["waiting_ms"] > out["queued"][1]["waiting_ms"]
    assert out["running"][0]["agent_name"] == "Kolejkowy"


async def test_queue_reports_agent_color_and_recent_outcomes(client, container):
    agent = (
        await client.post(
            "/api/agents",
            json={
                "name": "Kolorowy",
                "role": "Analityk",
                "avatar": {"color": "pink", "variant": 1},
            },
        )
    ).json()["id"]
    async with container.db.sessionmaker() as s:
        owner = (await identity.resolve_principal(s)).user_id
    await _run(container, agent, owner, "queued", age=timedelta(seconds=3))
    await _run(container, agent, owner, "failed", age=timedelta(seconds=20), took=5)
    await _run(container, agent, owner, "succeeded", age=timedelta(minutes=30), took=4)
    out = (await client.get("/api/runs/queue")).json()
    assert out["queued"][0]["agent_color"] == "pink"
    assert [f["status"] for f in out["finished"]] == ["failed"]


async def test_queue_hides_other_users_private_agent(client, container):
    agent = (await client.post("/api/agents", json={"name": "Tajny", "role": "Analityk"})).json()[
        "id"
    ]
    async with container.db.sessionmaker() as s:
        owner = (await identity.resolve_principal(s)).user_id
    await _run(container, agent, owner, "queued", age=timedelta(seconds=3))
    other = (
        await client.post("/api/users", json={"username": "ola", "roles": ["executor"]})
    ).json()
    async with container.db.sessionmaker() as s:
        user = await s.get(identity.User, other["id"])
        assert user is not None
        client._transport.app.state.identity_stub_principal = await identity.principal_for(s, user)
    assert (await client.get("/api/runs/queue")).json()["queued_total"] == 0


async def test_activity_of_unknown_agent_is_404(client):
    assert (await client.get("/api/agents/nie-ma/activity")).status_code == 404


async def test_activity_feed_merges_runs_and_short_calls_with_filters(client, container):
    from modules.runtime import AiCall

    agent = (
        await client.post("/api/agents", json={"name": "Dziennik", "role": "Analityk"})
    ).json()["id"]
    async with container.db.sessionmaker() as s:
        owner = (await identity.resolve_principal(s)).user_id
    await _run(container, agent, owner, "succeeded", age=timedelta(minutes=5), took=4)
    await _run(container, agent, owner, "failed", age=timedelta(minutes=3), took=2)
    async with container.db.sessionmaker() as s:
        s.add(
            AiCall(
                kind="text_assist",
                owner_id=owner,
                status="succeeded",
                runtime="claude-cli",
                duration_ms=900,
            )
        )
        await s.commit()
    out = (await client.get("/api/runs/activity")).json()
    assert out["total"] == 3
    assert [i["source"] for i in out["items"]] == ["call", "run", "run"]
    assert out["items"][0]["kind"] == "text_assist" and out["items"][1]["agent_name"] == "Dziennik"
    only_calls = (await client.get("/api/runs/activity?kind=text_assist")).json()
    assert only_calls["total"] == 1
    failed = (await client.get("/api/runs/activity?status=failed")).json()
    assert [i["status"] for i in failed["items"]] == ["failed"]
    page = (await client.get("/api/runs/activity?limit=1&offset=1")).json()
    assert page["total"] == 3 and [i["source"] for i in page["items"]] == ["run"]


async def test_complete_leaves_a_trace_in_the_activity_feed(client, container):
    from sqlalchemy import select

    from modules.runtime import AiCall

    runs = container.runs
    await runs.complete("Powiedz cześć", kind="text_assist", owner_id=None)
    async with container.db.sessionmaker() as s:
        rows = list(await s.scalars(select(AiCall)))
    assert (
        len(rows) == 1
        and rows[0].kind == "text_assist"
        and rows[0].status in ("succeeded", "failed")
    )


async def test_activity_feed_names_the_process_of_a_step(client, container):
    from sqlalchemy import text

    agent = (await client.post("/api/agents", json={"name": "Krok", "role": "Analityk"})).json()[
        "id"
    ]
    async with container.db.sessionmaker() as s:
        owner = (await identity.resolve_principal(s)).user_id
        s.add(
            AgentRun(
                agent_id=agent,
                agent_version=1,
                status="succeeded",
                prompt="x",
                workdir="w",
                session_id="s",
                owner_id=owner,
                kind="process",
                context_ref="run-1",
            )
        )
        await s.execute(
            text(
                "INSERT INTO process_runs (id, name, status, owner_id, process_version, spec, state, input, summary, created_at) "
                "VALUES ('run-1', 'Zamówienie', 'running', :o, 1, '{}', '{}', '', '', CURRENT_TIMESTAMP)"
            ),
            {"o": owner},
        )
        await s.commit()
    items = (await client.get("/api/runs/activity")).json()["items"]
    assert items[0]["kind"] == "process" and items[0]["context_name"] == "Zamówienie"
