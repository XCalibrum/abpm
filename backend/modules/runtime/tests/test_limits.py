# SPDX-License-Identifier: LicenseRef-ABPM
"""Limity tokenów: odmowa startu po przekroczeniu, limity domyślne i własne, wyłącznik, agenci systemowi."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from sqlalchemy import func, select, update

from modules.runtime import AiUsage, ClaudeCliRuntime
from modules.runtime.limits import LimitExceeded, count_tokens, used, window_start
from modules.runtime.tests.test_runs import _agent
from modules.settings import LIMITS_ENABLED

FAKE = Path(__file__).with_name("fake_claude.py")


@pytest.fixture
def fake_cli(container):
    container.runs.runtime = ClaudeCliRuntime([sys.executable, str(FAKE)])
    return container.runs


async def _spend(client, container, runs, agent, tokens: int, kind: str | None = None) -> str:
    r = await client.post("/api/runs", json={"agent_id": agent, "prompt": "Zrób to"})
    assert r.status_code == 201, r.text
    run_id = r.json()["id"]
    await runs.wait(run_id)
    # odczyt z pamięci podręcznej jest w ``tokens`` statystyk, ale nie liczy się do limitu
    values: dict = {
        "input_tokens": tokens,
        "output_tokens": 0,
        "cache_write_tokens": 0,
        "cache_read_tokens": 50_000,
        "tokens": tokens + 50_000,
    }
    if kind:
        values["kind"] = kind
    async with container.db.sessionmaker() as s:
        await s.execute(update(AiUsage).where(AiUsage.run_id == run_id).values(**values))
        await s.commit()
    return run_id


def test_count_tokens_skips_cache_reads_and_garbage():
    usage = {
        "input_tokens": 10,
        "output_tokens": 5,
        "cache_creation_input_tokens": 3,
        "cache_read_input_tokens": 99999,
        "x": "a",
    }
    assert count_tokens(usage) == 18
    assert count_tokens(None) == 0 and count_tokens({"input_tokens": -4}) == 0


def test_month_window_starts_on_the_first():
    from datetime import UTC, datetime

    now = datetime(2026, 12, 19, 15, 30, tzinfo=UTC)
    assert window_start("day", now) == datetime(2026, 12, 19, tzinfo=UTC)
    assert window_start("month", now) == datetime(2026, 12, 1, tzinfo=UTC)


async def test_default_limit_blocks_new_runs_until_raised_or_switched_off(
    client, container, fake_cli
):
    agent = await _agent(client)
    await _spend(client, container, fake_cli, agent, 1000)
    put = await client.put(
        "/api/limits", json={"scope": "user", "period": "day", "max_tokens": 500}
    )
    assert put.status_code == 200, put.text
    r = await client.post("/api/runs", json={"agent_id": agent, "prompt": "jeszcze"})
    assert r.status_code == 429 and "limit tokenów" in r.text
    me = (await client.get("/api/limits/me")).json()
    assert me["items"][0]["used"] == 1000 and me["items"][0]["remaining"] == 0
    assert me["items"][0]["inherited"] is True

    # wyłącznik globalny: limity zostają zapisane, ale nie działają
    off = await client.put(f"/api/settings/{LIMITS_ENABLED}", json={"value": False})
    assert off.status_code == 200, off.text
    assert (
        await client.post("/api/runs", json={"agent_id": agent, "prompt": "x"})
    ).status_code == 201
    await client.put(f"/api/settings/{LIMITS_ENABLED}", json={"value": True})
    await fake_cli.wait((await client.get("/api/runs")).json()["items"][0]["id"])


async def test_user_limit_overrides_default_and_is_per_runtime(client, container, fake_cli):
    agent = await _agent(client)
    await _spend(client, container, fake_cli, agent, 1000)
    me_id = (await client.get("/api/me")).json()["id"]
    await client.put("/api/limits", json={"scope": "user", "period": "day", "max_tokens": 500})
    own = await client.put(
        "/api/limits",
        json={"scope": "user", "user_id": me_id, "period": "day", "max_tokens": 5000},
    )
    assert own.status_code == 200
    assert (
        await client.post("/api/runs", json={"agent_id": agent, "prompt": "ok"})
    ).status_code == 201

    # limit innego wykonawcy nie dotyczy agenta na claude-cli
    await client.put(
        "/api/limits",
        json={
            "scope": "user",
            "user_id": me_id,
            "runtime": "copilot-cli",
            "period": "day",
            "max_tokens": 1,
        },
    )
    assert (
        await client.post("/api/runs", json={"agent_id": agent, "prompt": "ok2"})
    ).status_code == 201
    listing = (await client.get("/api/limits")).json()
    assert listing["enabled"] is True and len(listing["items"]) == 3
    mine = next(i for i in listing["items"] if i["user_id"] == me_id and i["runtime"] is None)
    assert mine["used"] >= 1000 and mine["user_name"]
    # usunięcie limitu własnego przywraca domyślny
    assert (await client.delete(f"/api/limits/{mine['id']}")).status_code == 204
    assert (
        await client.post("/api/runs", json={"agent_id": agent, "prompt": "po"})
    ).status_code == 429


async def test_system_agents_have_their_own_limit(client, container, fake_cli):
    agent = await _agent(client)
    await _spend(client, container, fake_cli, agent, 700, kind="repair")
    await client.put("/api/limits", json={"scope": "system", "period": "month", "max_tokens": 600})
    assert (
        await client.post("/api/runs", json={"agent_id": agent, "prompt": "zwykły"})
    ).status_code == 201
    from app.core.errors import DomainError
    from modules.runtime.limits import ensure_within

    async with container.db.sessionmaker() as s:
        with pytest.raises(DomainError) as exc:
            await ensure_within(s, owner_id=None, kind="repair", runtime="claude-cli")
        assert exc.value.code == "limits.exceeded" and "systemowi" in exc.value.message


#: krótkie zapytanie do atrapy CLI: wejście, wyjście i zapis cache z nagranego strumienia
async def _call_cost(container) -> int:
    async with container.db.sessionmaker() as s:
        spent = AiUsage.input_tokens + AiUsage.output_tokens + AiUsage.cache_write_tokens
        return int(await s.scalar(select(func.sum(spent)).where(AiUsage.run_id.is_(None))) or 0)


async def _used(container, scope: str, user_id: str | None = None) -> int:
    async with container.db.sessionmaker() as s:
        return await used(s, scope=scope, user_id=user_id, runtime=None, period="day")


async def test_short_calls_count_once_and_are_refused_over_the_limit(client, container, fake_cli):
    me = (await client.get("/api/me")).json()["id"]
    await client.put("/api/limits", json={"scope": "user", "period": "day", "max_tokens": 1})
    assert await fake_cli.complete("Cześć", kind="text_assist", owner_id=me)
    cost = await _call_cost(container)
    assert cost > 0 and await _used(container, "user", me) == cost
    assert await _used(container, "system") == 0

    with pytest.raises(LimitExceeded):
        await fake_cli.complete("Jeszcze", kind="process_ai", purpose="process", owner_id=me)
    r = await client.post("/api/forms/assist-text", json={"instruction": "Popraw", "text": "x"})
    assert r.status_code == 429 and "limit tokenów" in r.json()["error"]["message"]
    assert await _used(container, "user", me) == cost  # odmowa niczego nie zużywa

    # przebieg agenta: jeden wiersz, bez podwójnego liczenia
    await client.put("/api/limits", json={"scope": "user", "period": "day", "max_tokens": 10**6})
    await _spend(client, container, fake_cli, await _agent(client), 1000)
    assert await _used(container, "user", me) == cost + 1000


async def test_calls_without_owner_and_repair_use_the_system_limit(client, container, fake_cli):
    me = (await client.get("/api/me")).json()["id"]
    await client.put("/api/limits", json={"scope": "user", "period": "day", "max_tokens": 1})
    await client.put("/api/limits", json={"scope": "system", "period": "day", "max_tokens": 1})
    assert await fake_cli.complete("Źródło", kind="source_agent", purpose="process")
    assert await _used(container, "system") == await _call_cost(container) > 0
    assert await _used(container, "user", me) == 0
    with pytest.raises(LimitExceeded, match="systemowi"):
        await fake_cli.complete("Źródło", kind="source_agent", purpose="process")
    with pytest.raises(LimitExceeded, match="systemowi"):
        await fake_cli.complete_tracked("Napraw", me, "Asystent napraw")
    assert await fake_cli.complete("Moje", kind="text_assist", owner_id=me)


async def test_deleting_a_run_does_not_renew_the_limit(client, container, fake_cli):
    run_id = await _spend(client, container, fake_cli, await _agent(client), 1000)
    me = (await client.get("/api/me")).json()["id"]
    assert (await client.delete(f"/api/runs/{run_id}")).status_code == 204
    assert await _used(container, "user", me) == 1000
