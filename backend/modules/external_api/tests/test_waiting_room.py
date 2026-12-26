# SPDX-License-Identifier: LicenseRef-ABPM
"""Poczekalnia w API zewnętrznym: lista i zatrzymanie z telefonu. Zakres, przełącznik administratora i obcy."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select, update

from app.core.db import utcnow
from modules import identity
from modules.effects import Effect
from modules.engine import ProcessRun
from modules.external_api.tests.helpers import bearer, enable, login
from modules.human import HumanTask
from modules.identity import User, UserRole

READ = "/api/ext/v1/effects?state=waiting"


async def _waiting(container, owner_id: str | None = None) -> tuple[str, str]:
    async with container.db.sessionmaker() as s:
        owner_id = owner_id or (await s.scalars(select(User.id))).first()
        run = ProcessRun(
            owner_id=owner_id, process_version=1, name="Przelewy", spec={}, status="waiting_time"
        )
        s.add(run)
        await s.flush()
        effect = Effect(
            process_run_id=run.id,
            service_id="bank",
            service_name="Bank",
            operation="transfer",
            title="Przelew",
            effect_class="irreversible",
            args='{"kwota": 5}',
            outcome="waiting",
            held=True,
            started_at=utcnow(),
            send_at=utcnow() + timedelta(minutes=5),
        )
        s.add(effect)
        await s.commit()
        return effect.id, run.id


async def _token(client, scope: str) -> dict[str, str]:
    return bearer(await login(client, scope=scope))


async def test_list_and_stop_from_an_app(client, container):
    await enable(client, **{"external_api.desktop.tasks": True})
    h = await _token(client, "runs.read tasks.decide")
    effect_id, run_id = await _waiting(container)
    page = (await client.get(READ, headers=h)).json()
    assert page["total"] == 1
    [item] = page["items"]
    assert (item["id"], item["state"], item["service_name"]) == (effect_id, "waiting", "Bank")
    assert item["send_at"] and item["url"].endswith(f"/runs/{run_id}")
    r = await client.post(f"/api/ext/v1/effects/{effect_id}/stop", headers=h)
    assert r.status_code == 200 and r.json()["state"] == "stopped", r.text
    assert (
        await client.post(f"/api/ext/v1/effects/{effect_id}/stop", headers=h)
    ).status_code == 409
    assert (await client.get(READ, headers=h)).json()["items"] == []


async def test_scope_switch_and_login_are_required(client, container):
    await enable(client)
    effect_id, _run = await _waiting(container)
    stop = f"/api/ext/v1/effects/{effect_id}/stop"
    assert (await client.get(READ)).status_code == 401
    assert (await client.post(stop)).status_code == 401
    h = await _token(client, "runs.read tasks.decide")
    await enable(client, **{"external_api.desktop.tasks": False})
    assert (await client.get(READ, headers=h)).status_code == 404  # wyłączone przez administratora
    assert (await client.post(stop, headers=h)).status_code == 404
    await enable(client, **{"external_api.desktop.tasks": True})
    reader = await _token(client, "runs.read")
    assert (await client.post(stop, headers=reader)).status_code == 403
    async with container.db.sessionmaker() as s:
        assert (await s.get(Effect, effect_id)).outcome == "waiting"


async def test_stranger_sees_nothing_and_cannot_stop(client, container):
    await enable(client, **{"external_api.desktop.tasks": True})
    h = await _token(client, "runs.read tasks.decide")
    async with container.db.sessionmaker() as s:
        me = (await s.scalars(select(User))).first()
        ola = await identity.service.create_user(s, "ola", "Ola", ["executor"])
        await s.commit()
        ola_id, me_id = ola.id, me.id
    effect_id, _run = await _waiting(container, ola_id)
    async with container.db.sessionmaker() as s:  # osoba z tokenu przestaje być administratorem
        await s.execute(update(UserRole).where(UserRole.user_id == me_id).values(role="executor"))
        await s.commit()
    assert (await client.get(READ, headers=h)).json()["items"] == []
    r = await client.post(f"/api/ext/v1/effects/{effect_id}/stop", headers=h)
    assert r.status_code == 404, r.text


async def test_task_list_has_total_pages_and_search(client, container):
    await enable(client, **{"external_api.desktop.tasks": True})
    h = await _token(client, "tasks.read")
    async with container.db.sessionmaker() as s:
        owner = (await s.scalars(select(User.id))).first()
        for n in range(205):
            s.add(
                HumanTask(
                    owner_id=owner,
                    run_id="r",
                    step_id=f"s{n}",
                    kind="ack",
                    title=f"Sprawa {n:03d}",
                    created_at=utcnow() - timedelta(minutes=300 - n),
                )
            )
        await s.commit()
    page = (await client.get("/api/ext/v1/tasks", headers=h)).json()
    assert page["total"] == 205 and len(page["items"]) == 200
    assert page["items"][0]["title"] == "Sprawa 204"
    rest = (await client.get("/api/ext/v1/tasks?offset=200", headers=h)).json()
    assert [t["title"] for t in rest["items"]] == [f"Sprawa {n:03d}" for n in range(4, -1, -1)]
    found = (await client.get("/api/ext/v1/tasks?q=sprawa 01&limit=3", headers=h)).json()
    assert found["total"] == 10 and len(found["items"]) == 3
