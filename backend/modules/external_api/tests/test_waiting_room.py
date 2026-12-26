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
