# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

from sqlalchemy import select

from modules import human
from modules.audit import AuditLog
from modules.forms import Form
from modules.identity import Principal


async def _owner(container) -> Principal:
    from modules.identity import resolve_principal

    async with container.db.sessionmaker() as s:
        principal = await resolve_principal(s)
        await s.commit()
        return principal


async def test_create_is_idempotent_per_step_and_kind(container):
    owner = await _owner(container)
    async with container.db.sessionmaker() as s:
        a = await human.create(
            s,
            owner_id=owner.user_id,
            run_id="r1",
            step_id="x",
            kind="question",
            title="X",
            body="?",
        )
        b = await human.create(
            s,
            owner_id=owner.user_id,
            run_id="r1",
            step_id="x",
            kind="question",
            title="X",
            body="?",
        )
        c = await human.create(
            s, owner_id=owner.user_id, run_id="r1", step_id="x", kind="approval", title="X"
        )
        await s.commit()
        assert a.id == b.id != c.id
        assert len(await human.list_tasks(s)) == 2


async def test_complete_validates_audits_and_masks_secrets(container, client):
    owner = await _owner(container)
    form = Form.model_validate({"sections": [{"fields": [{"label": "Imię", "type": "text"}]}]})
    async with container.db.sessionmaker() as s:
        task = await human.create(
            s, owner_id=owner.user_id, run_id="r1", step_id="m", kind="manual", title="M", form=form
        )
        await s.commit()
        task_id = task.id
    r = await client.post(f"/api/tasks/{task_id}/complete", json={"values": {"imie": ""}})
    assert r.status_code == 422 and r.json()["error"]["issues"][0]["code"] == "forms.required"
    ok = await client.post(
        f"/api/tasks/{task_id}/complete", json={"values": {"imie": "Ala", "obce": "x"}}
    )
    assert ok.status_code == 200
    assert ok.json()["response"]["values"] == {"imie": "Ala"} and ok.json()["status"] == "done"
    assert (await client.get("/api/tasks")).json()["items"] == []
    assert len((await client.get("/api/tasks?all=true")).json()["items"]) == 1
    async with container.db.sessionmaker() as s:
        actions = list(
            await s.scalars(select(AuditLog.action).where(AuditLog.target_id == task_id))
        )
    assert actions == ["task.complete"]
