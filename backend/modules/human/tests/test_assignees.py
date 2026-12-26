# SPDX-License-Identifier: LicenseRef-ABPM
"""Kto widzi zadanie: dostęp do procesu albo wskazanie (osoba lub grupa)."""

from __future__ import annotations

import pytest
from sqlalchemy import false, select

from modules import human
from modules.human import HumanTask
from modules.identity import Principal, resolve_principal


def _person(user_id: str, *groups: str, admin: bool = False) -> Principal:
    return Principal(
        user_id=user_id,
        username=user_id,
        display_name=user_id,
        permissions=frozenset({"*"} if admin else {"task.work"}),
        group_ids=frozenset(groups),
    )


@pytest.fixture
def with_process_access():
    """Dostęp przez proces mają tylko osoby wymienione w ``allowed``."""
    allowed: set[str] = {"has-access"}

    def provider(viewer):
        ids = select(HumanTask.run_id)
        return ids if viewer.user_id in allowed else ids.where(false())

    human.RUN_ACCESS[:] = [provider]
    yield allowed
    human.RUN_ACCESS[:] = []


async def _task(container, **extra):
    async with container.db.sessionmaker() as s:
        owner = await resolve_principal(s)
        task = await human.create(
            s,
            owner_id=owner.user_id,
            run_id="r1",
            step_id=extra.pop("step_id", "m"),
            kind="manual",
            title="M",
            **extra,
        )
        await s.commit()
        return task.id


async def _sees(container, task_id: str, viewer: Principal) -> bool:
    async with container.db.sessionmaker() as s:
        return task_id in {t.id for t in await human.list_tasks(s, viewer=viewer)}


async def test_no_process_access_hides_task(container, with_process_access):
    task_id = await _task(container)
    assert await _sees(container, task_id, _person("has-access"))
    assert not await _sees(container, task_id, _person("stranger"))
    assert await _sees(container, task_id, _person("boss", admin=True))


async def test_assigned_person_and_group_see_task_without_process_access(
    container, with_process_access
):
    task_id = await _task(container, assignees={"user_ids": ["u1"], "group_ids": ["g1"]})
    assert await _sees(container, task_id, _person("u1"))
    assert await _sees(container, task_id, _person("u2", "g1"))
    assert not await _sees(container, task_id, _person("u3", "g2"))
    assert await _sees(container, task_id, _person("has-access"))


async def test_only_assigned_hides_task_from_others_with_process_access(
    container, with_process_access
):
    task_id = await _task(container, assignees={"user_ids": [], "group_ids": ["g1"], "only": True})
    assert await _sees(container, task_id, _person("u2", "g1"))
    assert not await _sees(container, task_id, _person("has-access"))
    assert await _sees(container, task_id, _person("boss", admin=True))


async def test_get_hides_foreign_task_as_not_found(container, with_process_access):
    task_id = await _task(container)
    async with container.db.sessionmaker() as s:
        with pytest.raises(Exception) as err:
            await human.get(s, task_id, _person("stranger"))
        assert "zadanie" in str(err.value) or "not_found" in str(err.value).lower()
