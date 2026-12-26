# SPDX-License-Identifier: LicenseRef-ABPM
"""Poczta agenta w poczekalni, na udawanym serwerze SMTP (zmyślone dane)."""

# ruff: noqa: F401, F811  (fixture world importowany z testów modułu effects)

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import select, update

from app.core.db import utcnow
from modules import mail
from modules.effects import Effect
from modules.effects.tests.test_effects import world
from modules.mcp_gateway import Grant
from modules.runtime import AgentRun
from tests.smtp_fake import FakeSmtp, running

LETTER = {
    "to": ["jan@firma.test"],
    "bcc": ["ola@firma.test"],
    "subject": "Raport",
    "body": "Poufna treść raportu",
}


@pytest.fixture
async def post(client, container, world):
    """Agent z prawem do poczty, poczekalnia 10 minut i działająca skrzynka."""
    r = await client.post("/api/skills", json={"name": "Poczta", "builtin_tools": ["mail"]})
    async with container.db.sessionmaker() as s:
        agent_id = (await s.get(AgentRun, world["agent"])).agent_id
    spec = (await client.get(f"/api/agents/{agent_id}")).json()["spec"]
    r = await client.put(f"/api/agents/{agent_id}", json={**spec, "skills": [r.json()["id"]]})
    assert r.status_code == 200, r.text
    grant = Grant(
        id="g",
        run_id=world["agent"],
        agent_id=agent_id,
        user_id=None,
        tools=frozenset(),
        builtins=frozenset(),
    )
    async with running(FakeSmtp()) as server:
        await _config(
            container,
            host="127.0.0.1",
            port=server.port,
            security="none",
            from_address="xbpm@firma.test",
            hold_minutes=10,
        )
        yield server, grant, agent_id, spec


async def _config(container, **values) -> None:
    async with container.db.sessionmaker() as s:
        await mail.save(s, values)
        await s.commit()


async def _send(container, grant: Grant, **over) -> str:
    return await container.mcp_builtins["send_email"].handler(grant, {**LETTER, **over})


async def _one(container) -> Effect:
    async with container.db.sessionmaker() as s:
        return (await s.scalars(select(Effect))).one()


async def _release(container) -> None:
    async with container.db.sessionmaker() as s:
        await s.execute(
            update(Effect)
            .where(Effect.outcome == "waiting")
            .values(send_at=utcnow() - timedelta(seconds=1))
        )
        await s.commit()
    await container.waiting.release_due()
    await container.waiting.drain()


async def test_mail_waits_shows_its_body_and_goes_out_once(client, container, world, post):
    server, grant, _agent, _spec = post
    answer = await _send(container, grant)
    e = await _one(container)
    assert e.id[:8] in answer and "Jeszcze nic się nie stało" in answer
    assert (e.kind, e.outcome, e.title) == ("mail", "waiting", "Raport")
    assert "Poufna" not in e.args and server.messages == []
    path = f"/api/process-runs/{world['run']}/effects"
    assert "Poufna treść" in (await client.get(path)).json()["items"][0]["args"]
    for _ in range(2):
        await _release(container)
    [message] = server.messages
    assert message["Subject"] == "Raport" and "Poufna treść" in message.get_content()
    e = await _one(container)
    assert (e.outcome, e.payload) == ("done", None)
    assert "Poufna" not in (await client.get(path)).text


async def test_stopped_mail_never_goes_out(client, container, world, post):
    server, grant, _agent, _spec = post
    await _send(container, grant)
    e = await _one(container)
    assert (await client.post(f"/api/effects/{e.id}/stop")).status_code == 200
    await _release(container)
    assert server.messages == [] and (await _one(container)).outcome == "stopped"


@pytest.mark.parametrize("change", ["group", "domain", "config"])
async def test_mail_is_checked_again_before_leaving(client, container, world, post, change):
    server, grant, agent_id, spec = post
    await _send(container, grant)
    if change == "group":
        await client.put(f"/api/agents/{agent_id}", json={**spec, "skills": []})
    elif change == "domain":
        await _config(container, agent_domains="inna.test")
    else:
        await _config(container, host="")
    await _release(container)
    e = await _one(container)
    assert e.outcome == "unsent" and e.error.startswith("Nie wysłano") and server.messages == []


async def test_bad_mail_is_refused_at_once(client, container, world, post):
    _server, grant, _agent, _spec = post
    assert (await _send(container, grant, to=["nie-adres@"])).startswith("Nie wysłano")
    async with container.db.sessionmaker() as s:
        assert list(await s.scalars(select(Effect))) == []


async def test_waiting_mail_counts_towards_the_limit(client, container, world, post):
    _server, grant, _agent, _spec = post
    answers = [await _send(container, grant) for _ in range(11)]
    assert "Limit" in answers[-1] and "Limit" not in answers[-2]


async def test_without_waiting_mail_is_sent_and_recorded(client, container, world, post):
    server, grant, _agent, _spec = post
    await _config(container, hold_minutes=0)
    assert "Wysłano" in await _send(container, grant)
    e = await _one(container)
    assert (e.kind, e.outcome, e.held) == ("mail", "done", False)
    assert "Poufna" not in e.args and len(server.messages) == 1


async def test_setting_is_saved_and_validated(client):
    assert (await client.get("/api/auth/mail")).json()["hold_minutes"] == 0
    r = await client.put("/api/auth/mail", json={"hold_minutes": 15})
    assert r.status_code == 200, r.text
    assert (await client.get("/api/auth/mail")).json()["hold_minutes"] == 15
    assert (await client.put("/api/auth/mail", json={"hold_minutes": 1441})).status_code == 422
