# SPDX-License-Identifier: LicenseRef-ABPM
"""Strumień na żywo (Zatoka): migawka, sekwencja zdarzeń, brak treści, uzgadnianie z bazą, przepełnienie."""

from __future__ import annotations

import asyncio
import json
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from pydantic import SecretStr

from app.core.db import utcnow
from modules.identity import Principal
from modules.runtime import AgentRun, ClaudeCliRuntime, live

FAKE = Path(__file__).with_name("fake_claude.py")
ADMIN = Principal("admin-1", "admin", "Admin", permissions=frozenset({"*"}))


@pytest.fixture
def fake_cli(container):
    container.runs.runtime = ClaudeCliRuntime([sys.executable, str(FAKE)])
    return container.runs


async def _agent(client, name="Żeglarz") -> str:
    r = await client.post("/api/agents", json={"name": name, "role": "Tester"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _user(client, name: str) -> Principal:
    r = await client.post("/api/users", json={"username": name, "roles": ["executor"]})
    assert r.status_code == 201, r.text
    return Principal(r.json()["id"], name, name, permissions=frozenset())


async def _db_run(container, agent_id: str, owner: str, status: str, **extra) -> str:
    async with container.db.sessionmaker() as s:
        run = AgentRun(
            agent_id=agent_id,
            agent_version=1,
            status=status,
            prompt="TAJNY PROMPT",
            workdir="w",
            session_id="s",
            owner_id=owner,
            **extra,
        )
        s.add(run)
        await s.commit()
        return run.id


async def _drain(sub: live.Subscription, until: str, timeout: float = 15.0) -> list[dict]:
    out: list[dict] = []

    async def read() -> None:
        while True:
            item = await sub.queue.get()
            assert item is not None
            out.append(item)
            if item["kind"] == until:
                return

    await asyncio.wait_for(read(), timeout)
    return out


async def test_snapshot_has_active_runs_and_respects_owner(client, container):
    agent = await _agent(client)
    user, stranger = await _user(client, "ola"), await _user(client, "ewa")
    mine = await _db_run(container, agent, user.user_id, "running", started_at=utcnow())
    other = await _db_run(container, agent, stranger.user_id, "queued")
    await _db_run(container, agent, user.user_id, "succeeded", finished_at=utcnow())
    hub = container.runs.live
    async with container.db.sessionmaker() as s:
        own = await hub.snapshot(s, user)
        everything = await hub.snapshot(s, ADMIN)
    assert [r["run_id"] for r in own["runs"]] == [mine]
    assert {r["run_id"] for r in everything["runs"]} == {mine, other}
    assert everything["queued"] == 1 and everything["slots"]["limit"] >= 1
    assert everything["slots"]["used"] == 1
    assert everything["last_hour"]["runs"] == 3
    assert everything["runs"][0]["agent_name"] == "Żeglarz"


async def test_snapshot_endpoint(client, container):
    agent = await _agent(client)
    stranger = await _user(client, "ewa")
    await _db_run(container, agent, stranger.user_id, "queued")
    body = (await client.get("/api/live/snapshot")).json()
    assert body["queued"] == 1 and len(body["runs"]) == 1  # stub dev = administrator


async def test_event_sequence_for_a_run(client, container, fake_cli):
    agent = await _agent(client)
    me = (await client.get("/api/me")).json()["id"]
    sub = fake_cli.live.subscribe(ADMIN)
    try:
        run = await fake_cli.start(agent_id=agent, prompt="Zrób to", owner_id=me)
        events = await _drain(sub, "run.finished")
    finally:
        fake_cli.live.unsubscribe(sub)
    kinds = [e["kind"] for e in events if e["run_id"] == run.id]
    assert kinds[0] == "run.queued" and kinds[1] == "run.started" and kinds[-1] == "run.finished"
    assert (
        kinds.index("run.tool_use") < kinds.index("run.tool_result") < kinds.index("run.finished")
    )
    use = next(e for e in events if e["kind"] == "run.tool_use")
    result = next(e for e in events if e["kind"] == "run.tool_result")
    assert use["tool"] and result["ok"] is True
    last = events[-1]
    assert last["status"] == "succeeded" and last["agent_name"] == "Żeglarz"
    assert all(e["agent_id"] == agent for e in events)


async def test_stream_never_carries_prompt_result_or_tool_input(client, container, fake_cli):
    agent = await _agent(client)
    me = (await client.get("/api/me")).json()["id"]
    marker = "ZNACZNIK_PROMPTU_9f3a"
    sub = fake_cli.live.subscribe(ADMIN)
    try:
        run = await fake_cli.start(agent_id=agent, prompt=f"Zrób {marker}", owner_id=me)
        events = await _drain(sub, "run.finished")
    finally:
        fake_cli.live.unsubscribe(sub)
    await fake_cli.wait(run.id)
    async with container.db.sessionmaker() as s:
        full = await fake_cli.get(s, run.id)
        stored = await fake_cli.events(s, run.id)
        snap = await fake_cli.live.snapshot(s, ADMIN)
    wire = json.dumps([*events, snap], ensure_ascii=False)
    assert marker not in wire
    assert full.result_text and full.result_text not in wire
    for e in stored:
        for value in (e.data.get("input") or {}).values():
            assert str(value) not in wire
        if e.data.get("text"):
            assert e.data["text"] not in wire
    allowed = set(live.LiveEvent.model_fields)
    assert all(set(e) <= allowed for e in events)


async def test_speak_is_throttled_into_impulses(client, container):
    hub = container.runs.live
    agent = await _agent(client)
    hub.track(
        "r1",
        agent_id=agent,
        agent_name="A",
        avatar={},
        owner_id="u",
        parent_run_id=None,
        conversation_id=None,
    )
    sub = hub.subscribe(ADMIN)
    try:
        for _ in range(50):
            hub.speak("r1", 10)
        speaks = []
        while not sub.queue.empty():
            speaks.append(sub.queue.get_nowait())
        assert len(speaks) == 1 and speaks[0]["kind"] == "run.speak" and speaks[0]["chars"] == 10
    finally:
        hub.unsubscribe(sub)


async def test_delegated_child_is_queued_with_parent(client, container):
    hub = container.runs.live
    agent = await _agent(client)
    sub = hub.subscribe(ADMIN)
    try:
        hub.track(
            "child",
            agent_id=agent,
            agent_name="Dziecko",
            avatar={},
            owner_id="u",
            parent_run_id="parent",
            conversation_id="rozmowa",
        )
        got = [sub.queue.get_nowait(), sub.queue.get_nowait()]
    finally:
        hub.unsubscribe(sub)
    assert [e["kind"] for e in got] == ["run.queued", "run.delegated"]
    assert got[0]["parent_run_id"] == "parent" and got[0]["conversation_id"] == "rozmowa"


async def test_events_are_filtered_by_owner(client, container):
    hub = container.runs.live
    agent = await _agent(client)
    user = await _user(client, "ola")
    mine, admin = hub.subscribe(user), hub.subscribe(ADMIN)
    try:
        hub.track(
            "x",
            agent_id=agent,
            agent_name="A",
            avatar={},
            owner_id="kto-inny",
            parent_run_id=None,
            conversation_id=None,
        )
        assert mine.queue.empty() and not admin.queue.empty()
    finally:
        hub.unsubscribe(mine)
        hub.unsubscribe(admin)


async def test_reconcile_picks_up_changes_written_straight_to_the_db(
    client, container, monkeypatch
):
    """Symulacja drugiego węzła: zapis prosto do bazy dociera do strumienia w ciągu kilku sekund."""
    monkeypatch.setattr(live, "RECONCILE_S", 0.2)
    monkeypatch.setattr(live, "IDLE_RECONCILE_S", 0.2)
    agent = await _agent(client)
    me = (await client.get("/api/me")).json()["id"]
    hub = container.runs.live
    sub = hub.subscribe(ADMIN)
    try:
        run_id = await _db_run(container, agent, me, "queued")
        first = await _drain(sub, "run.queued", timeout=3)
        assert first[-1]["run_id"] == run_id
        async with container.db.sessionmaker() as s:
            run = await s.get(AgentRun, run_id)
            assert run is not None
            run.status, run.started_at = "running", utcnow()
            await s.commit()
        assert (await _drain(sub, "run.started", timeout=3))[-1]["run_id"] == run_id
        async with container.db.sessionmaker() as s:
            run = await s.get(AgentRun, run_id)
            assert run is not None
            run.status, run.finished_at = "failed", utcnow() + timedelta(seconds=1)
            await s.commit()
        done = (await _drain(sub, "run.finished", timeout=3))[-1]
        assert done["status"] == "failed" and done["run_id"] == run_id
    finally:
        hub.unsubscribe(sub)


async def test_empty_bay_polls_db_rarely_until_a_local_run_wakes_it(client, container, monkeypatch):
    """Pusta sala: baza sprawdzana rzadko (IDLE_RECONCILE_S). Przebieg z tego węzła przywraca szybki rytm."""
    monkeypatch.setattr(live, "RECONCILE_S", 0.2)
    monkeypatch.setattr(live, "IDLE_RECONCILE_S", 60.0)
    agent = await _agent(client)
    me = (await client.get("/api/me")).json()["id"]
    hub = container.runs.live
    sub = hub.subscribe(ADMIN)
    run_id = ""
    try:
        await asyncio.sleep(0.05)
        run_id = await _db_run(container, agent, me, "queued")
        await asyncio.sleep(0.6)
        seen = []
        while not sub.queue.empty():
            seen.append(sub.queue.get_nowait())
        assert all(e and e.get("run_id") != run_id for e in seen)
        hub.track(
            "lokalny",
            agent_id=agent,
            agent_name="A",
            avatar={},
            owner_id=me,
            parent_run_id=None,
            conversation_id=None,
        )
        ids: set[str] = set()
        for _ in range(2):  # „lokalny” od razu, potem przebieg z bazy po przebudzonym uzgodnieniu
            ids |= {e["run_id"] for e in await _drain(sub, "run.queued", timeout=3)}
        assert {"lokalny", run_id} <= ids
    finally:
        hub.unsubscribe(sub)
        async with container.db.sessionmaker() as s:
            run = await s.get(AgentRun, run_id)
            if run is not None:  # nie zostawiamy przebiegu w kolejce dla pracownika w tle
                run.status, run.finished_at = "failed", utcnow()
                await s.commit()


async def test_overflowing_subscriber_is_dropped_alone(client, container, monkeypatch):
    monkeypatch.setattr(live, "QUEUE_MAX", 3)
    hub = container.runs.live
    agent = await _agent(client)
    slow, fast = hub.subscribe(ADMIN), hub.subscribe(ADMIN)
    try:
        for i in range(4):
            hub.track(
                f"r{i}",
                agent_id=agent,
                agent_name="A",
                avatar={},
                owner_id="u",
                parent_run_id=None,
                conversation_id=None,
            )
            while not fast.queue.empty():
                fast.queue.get_nowait()
        assert slow.dropped and slow not in hub._subs and fast in hub._subs
        assert slow.queue.get_nowait() is None
    finally:
        hub.unsubscribe(fast)


async def test_close_sends_bye_and_ends_streams(client, container):
    hub = container.runs.live
    sub = hub.subscribe(ADMIN)
    stream = hub.stream(sub)
    first = await anext(stream)
    assert first["kind"] == "snapshot"
    await hub.close()
    assert (await anext(stream))["kind"] == "bye"
    with pytest.raises(StopAsyncIteration):
        await anext(stream)


async def test_stream_over_limit_replaces_the_oldest_instead_of_refusing(client, container):
    hub = container.runs.live
    user = await _user(client, "ola")
    subs = [hub.subscribe(user) for _ in range(live.MAX_STREAMS_PER_USER)]
    admin = hub.subscribe(ADMIN)
    newest = hub.subscribe(user)
    try:
        oldest = subs[0]
        assert oldest.replaced and oldest not in hub._subs
        assert newest in hub._subs and admin in hub._subs and not admin.replaced
        assert sum(1 for s in hub._subs if s.principal.user_id == user.user_id) == (
            live.MAX_STREAMS_PER_USER
        )
        stream = hub.stream(oldest)
        assert (await anext(stream))["kind"] == "snapshot"
        assert (await anext(stream))["kind"] == "replaced"
    finally:
        for s in [*subs, admin, newest]:
            hub.unsubscribe(s)


async def test_stream_released_as_soon_as_client_disconnects(client, container):
    """Zamknięta karta albo zerwane połączenie zwalnia subskrypcję od razu, a nie przy następnym pingu."""
    hub = container.runs.live
    app = client._transport.app
    disconnected = asyncio.Event()
    first_body = asyncio.Event()
    sent: list[dict] = []

    async def receive() -> dict:
        if not sent:
            return {"type": "http.request", "body": b"", "more_body": False}
        await disconnected.wait()
        return {"type": "http.disconnect"}

    async def send(message: dict) -> None:
        sent.append(message)
        if message["type"] == "http.response.body" and message.get("body"):
            first_body.set()

    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/api/live/stream",
        "raw_path": b"/api/live/stream",
        "root_path": "",
        "query_string": b"",
        "headers": [(b"host", b"test"), (b"accept", b"text/event-stream")],
        "client": ("127.0.0.1", 1),
        "server": ("test", 80),
        "state": {},
    }
    task = asyncio.create_task(app(scope, receive, send))
    await asyncio.wait_for(first_body.wait(), 5)
    assert len(hub._subs) == 1
    disconnected.set()
    await asyncio.wait_for(task, 2)  # bez czekania na ping (15 s)
    assert not hub._subs


async def test_demote_ends_live_streams_with_bye(client, container, monkeypatch):
    monkeypatch.setattr(container.settings, "node_token", SecretStr("wezel"))
    hub = container.runs.live
    sub = hub.subscribe(ADMIN)
    stream = hub.stream(sub)
    assert (await anext(stream))["kind"] == "snapshot"
    r = await client.post("/api/internal/demote", headers={"X-Node-Token": "wezel"})
    assert r.status_code == 200, r.text
    assert (await anext(stream))["kind"] == "bye"
