# SPDX-License-Identifier: LicenseRef-ABPM
"""Lista zadań przy dużej skali: nic nie ginie za cudzymi zadaniami, strony, szukanie i liczniki."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from modules import human
from modules.engine import ProcessRun
from modules.human import HumanTask
from modules.identity import Principal, User

START = datetime(2026, 12, 1, tzinfo=UTC)


def _person(user_id: str, *groups: str, admin: bool = False) -> Principal:
    return Principal(
        user_id=user_id,
        username=user_id,
        display_name=user_id,
        permissions=frozenset({"*"} if admin else {"task.work"}),
        group_ids=frozenset(groups),
    )


def _task(n: int, *, run_id: str = "r", title: str = "", **given: Any) -> HumanTask:
    assignees = given.pop("assignees", {})
    return HumanTask(
        id=f"task-{n:05d}",
        owner_id="",
        run_id=run_id,
        step_id=f"s{n}",
        kind=given.pop("kind", "question"),
        title=title or f"Zadanie {n}",
        assignees=assignees,
        created_at=START + timedelta(minutes=n),
        **given,
    )


def _only(*users: str, groups: tuple[str, ...] = ()) -> dict[str, Any]:
    return {"user_ids": list(users), "group_ids": list(groups), "only": True}


async def _users(container, *ids: str) -> None:
    async with container.db.sessionmaker() as s:
        for user_id in ("owner", *ids):
            if await s.get(User, user_id) is None:
                s.add(User(id=user_id, username=user_id, display_name=user_id))
        await s.commit()


async def _add(container, *tasks: HumanTask) -> None:
    await _users(container)
    async with container.db.sessionmaker() as s:
        for task in tasks:
            task.owner_id = "owner"
        s.add_all(tasks)
        await s.commit()


async def test_old_task_is_not_lost_behind_newer_tasks_of_others(container):
    mine = _task(0, assignees=_only("me"))
    await _add(container, mine, *(_task(n, assignees=_only("other")) for n in range(1, 251)))
    async with container.db.sessionmaker() as s:
        found = await human.list_tasks(s, viewer=_person("me"))
    assert [t.id for t in found] == [mine.id]


async def test_cancel_for_run_closes_every_task_of_a_long_loop(container):
    await _add(container, *(_task(n, run_id="loop") for n in range(230)))
    async with container.db.sessionmaker() as s:
        await human.cancel_for_run(s, "loop")
        await s.commit()
        assert await human.list_tasks(s, run_id="loop") == []


async def test_visibility_and_decision_in_sql_match_the_rules(container):
    group = _only(groups=("g-fin",))
    await _add(
        container,
        _task(1, assignees=_only("me")),
        _task(2, assignees=_only("other")),
        _task(3, assignees=group),
        _task(4, assignees={"user_ids": ["other"], "group_ids": [], "only": False}),
        _task(5),
        _task(6, assignees=_only("other", "me")),
        _task(7, kind="repair"),
        _task(8, kind="repair_process"),
        _task(9, world_id="world"),
    )
    human.RUN_ACCESS[:] = []  # bez silnika: każdy ma dostęp przez proces
    async with container.db.sessionmaker() as s:
        for viewer in (_person("me"), _person("me", "g-fin"), _person("boss", admin=True)):
            found = await human.list_tasks(s, viewer=viewer)
            own = await human.list_tasks(s, viewer=viewer, own=True)
            every = await human.list_tasks(s)
            expected = {t.id for t in found}
            assert await human.visible_set(s, every, viewer) == expected
            decided = {t.id for t in found if human.can_decide(t, viewer)}
            assert {t.id for t in own} <= decided
        plain = {t.id[-1] for t in await human.list_tasks(s, viewer=_person("me"))}
        assert plain == {"1", "4", "5", "6"}
        grouped = {t.id[-1] for t in await human.list_tasks(s, viewer=_person("me", "g-fin"))}
        assert grouped == {"1", "3", "4", "5", "6"}
        boss = _person("boss", admin=True)
        assert {t.id[-1] for t in await human.list_tasks(s, viewer=boss)} == set("12345678")
        # zadanie przydzielone osobno jednej innej osobie nie trafia do aplikacji administratora
        assert {t.id[-1] for t in await human.list_tasks(s, viewer=boss, own=True)} == set("345678")
        mine = await human.list_tasks(s, viewer=_person("me"), own=True)
        assert {t.id[-1] for t in mine} == {"1", "5", "6"}


async def test_process_access_is_applied_before_the_page(container):
    await _users(container, "me", "x")
    async with container.db.sessionmaker() as s:
        for run_id, owner, name in (("mine", "me", "Łódź faktury"), ("theirs", "x", "Urlopy")):
            run = ProcessRun(id=run_id, owner_id=owner, name=name, spec={}, status="waiting_human")
            run.process_version = 1
            s.add(run)
        await s.commit()
    await _add(
        container,
        *(_task(n, run_id="mine", title=f"Faktura {n}") for n in range(30)),
        *(_task(n, run_id="theirs") for n in range(30, 300)),
    )
    me = _person("me")
    async with container.db.sessionmaker() as s:
        f = human.TaskFilter(me)
        assert await human.count_tasks(s, f) == 30
        page = await human.list_tasks(s, viewer=me, oldest_first=True, limit=10, offset=20)
        assert [t.title for t in page] == [f"Faktura {n}" for n in range(20, 30)]
        assert await human.process_counts(s, f) == [("Łódź faktury", 30)]
        assert await human.count_tasks(s, human.TaskFilter(me, q="łódź")) == 30
        assert await human.count_tasks(s, human.TaskFilter(me, q="faktura 2")) == 11
        assert await human.count_tasks(s, human.TaskFilter(me, q="%")) == 0
        assert await human.count_tasks(s, human.TaskFilter(me, process=["Urlopy"])) == 0
        assert await human.position(s, f, "task-00025", oldest_first=True) == 25
        assert await human.position(s, f, "task-00025") == 4
        assert await human.position(s, f, "task-00100") is None


async def test_api_pages_count_search_and_shows_the_page_of_a_task(client, container):
    await _add(container, *(_task(n, title=f"Sprawa {n:03d}") for n in range(230)))
    first = (await client.get("/api/tasks")).json()
    assert first["total"] == first["total_all"] == 230 and len(first["items"]) == 200
    assert first["processes"] == [{"name": "", "count": 230}]
    assert first["items"][0]["same_run"]["count"] == 229
    page = (await client.get("/api/tasks?order=oldest&limit=10&around=task-00215")).json()
    assert page["offset"] == 210 and page["items"][5]["title"] == "Sprawa 215"
    past = (await client.get("/api/tasks?order=oldest&limit=10&offset=900")).json()
    assert past["offset"] == 220 and len(past["items"]) == 10
    found = (await client.get("/api/tasks?q=sprawa 22&process=")).json()
    assert found["total"] == 10 and found["total_all"] == 230
    assert (await client.get("/api/tasks?count=true")).json() == {"items": [], "total": 230}
    assert (await client.get("/api/tasks?limit=1000")).status_code == 422
