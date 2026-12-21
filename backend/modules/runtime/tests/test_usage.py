# SPDX-License-Identifier: LicenseRef-ABPM
"""Zużycie AI: zapis per wywołanie (przebieg, delegacja, krótkie zapytanie) i statystyki administratora."""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select, text

from modules import identity
from modules.identity import sessions
from modules.runtime import AgentRun, AiUsage, ClaudeCliRuntime
from modules.runtime.tests.test_runs import _agent
from modules.runtime.usage_stats import Filters, summary, unit_for

FAKE = Path(__file__).with_name("fake_claude.py")
PASSWORD = "Atrapa-Testowa#7x9-test"
#: liczby z nagranego wyniku atrapy (fixtures/tool_call.jsonl)
FAKE_TOKENS = 4 + 78 + 8190 + 1156


@pytest.fixture
def fake_cli(container):
    container.runs.runtime = ClaudeCliRuntime([sys.executable, str(FAKE)])
    return container.runs


async def _rows(container) -> list[AiUsage]:
    async with container.db.sessionmaker() as s:
        return list(await s.scalars(select(AiUsage).order_by(AiUsage.created_at)))


async def test_agent_run_records_tokens_cost_turns_and_duration(client, container, fake_cli):
    agent = await _agent(client)
    r = await client.post("/api/runs", json={"agent_id": agent, "prompt": "Zrób to"})
    run_id = r.json()["id"]
    await fake_cli.wait(run_id)
    [row] = await _rows(container)
    assert row.run_id == run_id and row.source == "agent" and row.agent_id == agent
    assert row.status == "succeeded" and row.tokens == FAKE_TOKENS
    assert (row.input_tokens, row.output_tokens) == (4, 78)
    assert (row.cache_read_tokens, row.cache_write_tokens) == (8190, 1156)
    assert row.cost_usd == pytest.approx(0.0004857) and row.num_turns == 2
    assert row.duration_ms is not None and row.finished_at is not None


async def test_process_and_delegation_runs_carry_the_process(client, container, fake_cli):
    agent = await _agent(client)
    async with container.db.sessionmaker() as s:
        owner = (await identity.resolve_principal(s)).user_id
        await s.execute(
            text(
                "INSERT INTO process_runs (id, process_id, name, status, owner_id, process_version, spec, "
                "state, input, summary, created_at) VALUES ('pr-1', 'proc-1', 'Zamówienie', 'running', :o, "
                "1, '{}', '{}', '', '', CURRENT_TIMESTAMP)"
            ),
            {"o": owner},
        )
        await s.commit()
    parent = await fake_cli.start(
        agent_id=agent, prompt="krok", owner_id=owner, kind="process", context_ref="pr-1"
    )
    await fake_cli.wait(parent.id)
    child = await fake_cli.start(
        agent_id=agent, prompt="pomóż", owner_id=owner, parent_run_id=parent.id
    )
    await fake_cli.wait(child.id)
    rows = {r.run_id: r for r in await _rows(container)}
    assert rows[parent.id].source == "process" and rows[parent.id].process_id == "proc-1"
    assert rows[child.id].kind == "delegation" and rows[child.id].source == "process"
    assert rows[child.id].process_run_id == "pr-1" and rows[child.id].process_id == "proc-1"


async def test_cancelled_run_closes_its_usage_row(client, container, fake_cli):
    agent = await _agent(client)
    async with container.db.sessionmaker() as s:
        owner = (await identity.resolve_principal(s)).user_id
    run = await fake_cli.start(agent_id=agent, prompt="SLEEP", owner_id=owner)
    await fake_cli.cancel(run.id)
    await fake_cli.wait(run.id)
    [row] = await _rows(container)
    assert row.status == "cancelled" and row.finished_at is not None


async def test_short_call_is_recorded_with_numbers(client, container, fake_cli):
    out = await fake_cli.complete("Powiedz cześć", kind="text_assist", owner_id=None)
    assert out
    [row] = await _rows(container)
    assert row.source == "assist" and row.kind == "text_assist" and row.run_id is None
    assert row.tokens == FAKE_TOKENS and row.cost_usd == pytest.approx(0.0004857)


async def test_chat_on_a_page_counts_as_page_source(client, container, fake_cli):
    agent = await _agent(client)
    async with container.db.sessionmaker() as s:
        owner = (await identity.resolve_principal(s)).user_id
    run = await fake_cli.start(
        agent_id=agent,
        prompt="hej",
        owner_id=owner,
        kind="chat",
        conversation_id="c-1",
        source="page",
    )
    await fake_cli.wait(run.id)
    run2 = await fake_cli.start(
        agent_id=agent, prompt="hej", owner_id=owner, kind="chat", conversation_id="c-2"
    )
    await fake_cli.wait(run2.id)
    rows = {r.run_id: r for r in await _rows(container)}
    assert rows[run.id].source == "page" and rows[run.id].conversation_id == "c-1"
    assert rows[run2.id].source == "chat"


def _usage(**kw) -> AiUsage:
    base = {
        "source": "chat",
        "kind": "chat",
        "status": "succeeded",
        "input_tokens": 0,
        "output_tokens": 0,
        "cache_read_tokens": 0,
        "cache_write_tokens": 0,
        "tokens": 0,
    }
    return AiUsage(**{**base, **kw})


async def _seed(container) -> str:
    now = datetime.now(UTC)
    async with container.db.sessionmaker() as s:
        owner = (await identity.resolve_principal(s)).user_id
        s.add_all(
            [
                _usage(
                    agent_id="a-1",
                    owner_id=owner,
                    model="opus",
                    tokens=100,
                    cost_usd=0.5,
                    duration_ms=1000,
                    conversation_id="c-1",
                    created_at=now - timedelta(hours=1),
                ),
                _usage(
                    agent_id="a-1",
                    owner_id=owner,
                    model="opus",
                    tokens=50,
                    cost_usd=0.25,
                    duration_ms=5000,
                    status="failed",
                    created_at=now - timedelta(hours=2),
                ),
                _usage(
                    agent_id="a-2",
                    source="process",
                    kind="process",
                    process_id="p-1",
                    process_run_id="pr-1",
                    owner_id=owner,
                    model="haiku",
                    tokens=1000,
                    cost_usd=None,
                    duration_ms=200,
                    created_at=now - timedelta(days=3),
                ),
                _usage(
                    source="assist",
                    kind="text_assist",
                    model="haiku",
                    tokens=10,
                    duration_ms=50,
                    created_at=now - timedelta(days=40),
                ),
            ]
        )
        await s.commit()
    return owner


async def test_summary_tiles_and_series(client, container):
    await _seed(container)
    since = (datetime.now(UTC) - timedelta(days=7)).isoformat()
    out = (await client.get("/api/usage/summary", params={"since": since})).json()
    assert out["calls"] == 3 and out["tokens"] == 1150
    assert out["cost_usd"] == pytest.approx(0.75) and out["priced_calls"] == 2
    assert out["max_ms"] == 5000 and out["avg_ms"] == (1000 + 5000 + 200) // 3
    assert out["errors"] == 1 and out["unit"] == "day"
    assert len(out["series"]) in (8, 9) and sum(b["calls"] for b in out["series"]) == 3
    only = (await client.get("/api/usage/summary", params={"model": "haiku"})).json()
    assert only["calls"] == 2 and only["unit"] == "month"


async def test_groups_sort_by_cost_tokens_and_duration(client, container):
    await _seed(container)
    by_agent = (await client.get("/api/usage/groups", params={"by": "agent"})).json()
    assert by_agent["total"] == 2 and [i["key"] for i in by_agent["items"]] == ["a-1", "a-2"]
    assert by_agent["items"][0]["cost_usd"] == pytest.approx(0.75)
    tokens = (
        await client.get("/api/usage/groups", params={"by": "agent", "sort": "tokens"})
    ).json()
    assert tokens["items"][0]["key"] == "a-2"
    longest = (
        await client.get("/api/usage/groups", params={"by": "model", "sort": "max_ms"})
    ).json()
    assert [i["key"] for i in longest["items"]] == ["opus", "haiku"]
    process = (await client.get("/api/usage/groups", params={"by": "process"})).json()
    assert process["total"] == 1 and process["items"][0]["key"] == "p-1"
    users = (await client.get("/api/usage/groups", params={"by": "user"})).json()
    assert users["total"] == 2  # użytkownik i wywołanie systemowe bez właściciela
    page = (
        await client.get("/api/usage/groups", params={"by": "source", "limit": 1, "offset": 1})
    ).json()
    assert page["total"] == 3 and len(page["items"]) == 1


async def test_calls_list_sorts_filters_and_links(client, container):
    owner = await _seed(container)
    out = (await client.get("/api/usage/calls", params={"sort": "duration"})).json()
    assert out["total"] == 4 and out["items"][0]["duration_ms"] == 5000
    assert out["items"][0]["user_id"] == owner
    links = {i["tokens"]: i["link"] for i in out["items"]}
    assert links[100] == "/agents/a-1/chat/c-1" and links[1000] == "/runs/pr-1"
    assert links[10] is None
    proc = (await client.get("/api/usage/calls", params={"process_id": "p-1"})).json()
    assert proc["total"] == 1
    src = (await client.get("/api/usage/calls", params={"source": "assist"})).json()
    assert src["total"] == 1
    bad = await client.get("/api/usage/calls", params={"source": "x"})
    assert bad.status_code == 400
    models = (await client.get("/api/usage/models")).json()
    assert models["items"] == ["haiku", "opus"]


async def test_usage_is_for_administrators_only(client, container):
    async with container.db.sessionmaker() as s:
        user = await identity.service.create_user(s, "jan", "Jan", ["executor"])
        await sessions.set_password(s, user, PASSWORD)
        await s.commit()
    container.settings.auth_enabled = True
    r = await client.post(
        "/api/auth/login", json={"username": "jan", "password": PASSWORD, "bearer": True}
    )
    client.cookies.clear()
    jan = {"Authorization": f"Bearer {r.json()['token']}"}
    for path in ("summary", "groups", "calls", "models"):
        assert (await client.get(f"/api/usage/{path}", headers=jan)).status_code == 403


def test_chart_unit_follows_the_period():
    now = datetime(2026, 12, 20, tzinfo=UTC)
    assert unit_for(now - timedelta(days=1), now) == "hour"
    assert unit_for(now - timedelta(days=30), now) == "day"
    assert unit_for(now - timedelta(days=365), now) == "month"
    assert unit_for(None, now) == "month"


async def test_series_uses_local_time_of_the_browser(container):
    async with container.db.sessionmaker() as s:
        s.add(_usage(tokens=5, created_at=datetime(2026, 12, 19, 23, 30, tzinfo=UTC)))
        await s.commit()
        f = Filters(
            since=datetime(2026, 12, 19, tzinfo=UTC), until=datetime(2026, 12, 22, tzinfo=UTC)
        )
        utc = await summary(s, f, 0)
        warsaw = await summary(s, f, -60)
    assert utc["unit"] == "day"
    assert next(b for b in utc["series"] if b["calls"])["at"] == "2026-12-19"
    assert next(b for b in warsaw["series"] if b["calls"])["at"] == "2026-12-20"


async def test_agent_runs_are_not_mixed_with_usage_ids(container):
    """Usunięcie przebiegu nie kasuje historii zużycia (brak klucza obcego)."""
    async with container.db.sessionmaker() as s:
        s.add(_usage(run_id="gone", tokens=1))
        await s.commit()
        assert await s.scalar(select(AgentRun).where(AgentRun.id == "gone")) is None
        assert (await s.scalar(select(AiUsage.tokens).where(AiUsage.run_id == "gone"))) == 1
