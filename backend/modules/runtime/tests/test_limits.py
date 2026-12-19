# SPDX-License-Identifier: LicenseRef-ABPM
"""Limity tokenów: odmowa startu po przekroczeniu, limity domyślne i własne, wyłącznik, agenci systemowi."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from sqlalchemy import update

from modules.runtime import AgentRun, ClaudeCliRuntime
from modules.runtime.limits import count_tokens, window_start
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
    values: dict = {"tokens": tokens}
    if kind:
        values["kind"] = kind
    async with container.db.sessionmaker() as s:
        await s.execute(update(AgentRun).where(AgentRun.id == run_id).values(**values))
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
