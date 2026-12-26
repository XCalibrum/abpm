# SPDX-License-Identifier: LicenseRef-ABPM
"""Przyjęcie zadania: równoczesność, przejęcie, wygaśnięcie, uprawnienia i odpowiedź."""

from __future__ import annotations

import asyncio
from datetime import timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import update

from app.core.db import Database, utcnow
from app.core.errors import Conflict, Forbidden, NotFound
from app.wiring import Container
from modules import human
from modules.identity import Principal, User

PEOPLE = ("anna", "jan", "ola")


def person(user_id: str, *, admin: bool = False) -> Principal:
    perms = {"*"} if admin else {"task.work"}
    return Principal(
        user_id=user_id,
        username=user_id,
        display_name=user_id.title(),
        permissions=frozenset(perms),
    )


ANNA, JAN, OLA = person("anna"), person("jan"), person("ola")


@pytest.fixture
async def task_id(db: Database) -> str:
    async with db.sessionmaker() as s:
        for n in PEOPLE:
            s.add(User(id=n, username=n, display_name=n.title()))
        task = await human.create(
            s,
            owner_id="anna",
            run_id="run-1",
            step_id="step-1",
            kind="approval",
            title="Akceptacja faktury",
            assignees={"user_ids": ["anna", "jan"], "group_ids": []},
        )
        await s.commit()
        return task.id


async def claim(db: Database, who: Principal, tid: str, take_from: str | None = None) -> None:
    async with db.sessionmaker() as s:
        task = await human.service.get_to_decide(s, tid, who)
        await human.claims.claim(s, who, task, take_from=take_from)
        await s.commit()


async def holder(db: Database, tid: str) -> str | None:
    async with db.sessionmaker() as s:
        return human.claims.holder(await human.get(s, tid))


async def answer(db: Database, who: Principal, tid: str) -> None:
    async with db.sessionmaker() as s:
        await human.complete(s, who, tid, decision="approve")
        await s.commit()


async def test_two_claims_at_once_only_one_wins(db: Database, task_id: str) -> None:
    results = await asyncio.gather(
        claim(db, ANNA, task_id), claim(db, JAN, task_id), return_exceptions=True
    )
    lost = [r for r in results if r is not None]
    assert len(lost) == 1
    assert isinstance(lost[0], Conflict)
    assert lost[0].code == "human.claimed"
    winner = "anna" if results[0] is None else "jan"
    assert winner.title() in lost[0].message
    assert await holder(db, task_id) == winner


async def test_two_answers_at_once_only_one_is_saved(db: Database, task_id: str) -> None:
    results = await asyncio.gather(
        answer(db, ANNA, task_id), answer(db, JAN, task_id), return_exceptions=True
    )
    lost = [r for r in results if r is not None]
    assert len(lost) == 1
    assert isinstance(lost[0], Conflict)
    assert lost[0].code == "human.closed"


async def test_old_client_answers_unclaimed_task(db: Database, task_id: str) -> None:
    await answer(db, JAN, task_id)


async def test_answer_of_task_taken_by_other_is_refused(db: Database, task_id: str) -> None:
    await claim(db, ANNA, task_id)
    with pytest.raises(Conflict) as err:
        await answer(db, JAN, task_id)
    assert err.value.code == "human.claimed"
    await answer(db, ANNA, task_id)


async def test_take_over_needs_the_holder_shown_on_screen(db: Database, task_id: str) -> None:
    await claim(db, ANNA, task_id)
    with pytest.raises(Conflict):
        await claim(db, JAN, task_id)
    with pytest.raises(Conflict):
        await claim(db, JAN, task_id, take_from="ola")
    await claim(db, JAN, task_id, take_from="anna")
    assert await holder(db, task_id) == "jan"
    async with db.sessionmaker() as s:
        task = await human.get(s, task_id)
        assert not await human.claims.renew(s, ANNA, task)


async def test_claim_expires_after_idle_time(db: Database, task_id: str) -> None:
    await claim(db, ANNA, task_id)
    async with db.sessionmaker() as s:
        old = utcnow() - human.claims.CLAIM_IDLE - timedelta(seconds=1)
        await s.execute(update(human.HumanTask).values(claim_seen_at=old))
        await s.commit()
    assert await holder(db, task_id) is None
    await claim(db, JAN, task_id)
    assert await holder(db, task_id) == "jan"


async def test_release_returns_task_and_only_own(db: Database, task_id: str) -> None:
    await claim(db, ANNA, task_id)
    async with db.sessionmaker() as s:
        task = await human.get(s, task_id)
        await human.claims.release(s, JAN, task)
        assert human.claims.holder(task) == "anna"
        await human.claims.release(s, ANNA, task)
        await s.commit()
    assert await holder(db, task_id) is None


async def test_person_outside_task_cannot_claim(db: Database, task_id: str) -> None:
    with pytest.raises((Forbidden, NotFound)):
        await claim(db, OLA, task_id)


async def test_closed_task_cannot_be_claimed(db: Database, task_id: str) -> None:
    await answer(db, ANNA, task_id)
    with pytest.raises(Conflict) as err:
        await claim(db, JAN, task_id)
    assert err.value.code == "human.closed"


async def test_shared_only_when_more_than_one_person_can_decide(db: Database, task_id: str) -> None:
    async with db.sessionmaker() as s:
        task = await human.get(s, task_id)
        assert await human.claims.is_shared(s, task)
        task.assignees = {"user_ids": ["anna"], "group_ids": []}
        assert not await human.claims.is_shared(s, task)


async def test_claim_api_shows_holder_and_refuses_other_answer(
    client: AsyncClient, container: Container
) -> None:
    async with container.db.sessionmaker() as s:
        s.add(User(id="ola", username="ola", display_name="Ola"))
        task = await human.create(
            s,
            owner_id="ola",
            run_id="run-1",
            step_id="step-1",
            kind="approval",
            title="Akceptacja urlopu",
        )
        await s.commit()
        tid = task.id
    free = (await client.get(f"/api/tasks/{tid}/claim")).json()
    assert free["claim"] is None
    assert free["status"] == "open"
    # ktoś inny ma zadanie (w testach bez logowania klient jest administratorem)
    async with container.db.sessionmaker() as s:
        await human.claims.claim(s, OLA, await human.get(s, tid))
        await s.commit()
    taken = (await client.get(f"/api/tasks/{tid}/claim")).json()["claim"]
    assert taken["name"] == "Ola"
    assert taken["mine"] is False
    assert (await client.get("/api/tasks")).json()["items"][0]["claim"]["name"] == "Ola"
    refused = await client.post(f"/api/tasks/{tid}/complete", json={"decision": "approve"})
    assert refused.status_code == 409
    assert "Ola" in refused.json()["error"]["message"]
    assert (await client.patch(f"/api/tasks/{tid}/draft", json={})).status_code == 409
    assert (await client.post(f"/api/tasks/{tid}/claim", json={})).status_code == 409
    taken_over = await client.post(f"/api/tasks/{tid}/claim", json={"take_from": "ola"})
    assert taken_over.json()["claim"]["mine"] is True
    released = await client.delete(f"/api/tasks/{tid}/claim")
    assert released.json()["claim"] is None
    ok = await client.post(f"/api/tasks/{tid}/complete", json={"decision": "approve"})
    assert ok.status_code == 200
    done = await client.post(f"/api/tasks/{tid}/complete", json={"decision": "approve"})
    assert done.json()["error"]["code"] == "human.closed"
