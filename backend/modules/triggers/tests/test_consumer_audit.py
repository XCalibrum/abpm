# SPDX-License-Identifier: LicenseRef-ABPM
"""Audyt użycia poświadczenia przez konsumentów: wpis przy uruchomieniu, nie przy każdym cyklu sprawdzania."""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import delete, func, select, update

from modules.audit import AuditLog
from modules.credentials import Credential
from modules.triggers.tests.test_kafka_security import _cred, _Idle, _kafka


@pytest.fixture
def seen(container):
    configs: list[dict] = []

    def factory(cfg):
        configs.append(dict(cfg))
        return _Idle()

    container.triggers.consumer_factory = factory
    container.triggers.rabbit_factory = factory
    return configs


async def _uses(container) -> int:
    async with container.db.sessionmaker() as s:
        return int(
            await s.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(AuditLog.action == "credential.use")
            )
            or 0
        )


async def _tick(container) -> None:
    await container.triggers.reconcile_consumers()
    await asyncio.sleep(0.1)


async def _service(client, kind: str, cred_id: str) -> str:
    if kind == "kafka":
        r = await _kafka(client, credential_id=cred_id, tls=True)
    else:
        r = await client.post(
            "/api/trigger-services",
            json={
                "name": "Rabbit",
                "kind": "rabbitmq",
                "event_name": "z_rabbita",
                "config": {"url": "amqps://rabbit", "queue": "q", "credential_id": cred_id},
            },
        )
    assert r.status_code == 201, r.text
    return r.json()["id"]


@pytest.mark.parametrize("broker", ["kafka", "rabbitmq"])
@pytest.mark.parametrize("kind", ["basic", "bearer", "oauth2_client_credentials"])
async def test_idle_ticks_add_no_audit_and_secret_change_restarts(
    client, container, seen, broker, kind
):
    cred = await _cred(client, kind=kind)
    await _service(client, broker, cred["id"])
    for _ in range(4):
        await _tick(container)
    assert len(seen) == 1 and await _uses(container) == 1

    # zmiana samej nazwy nie dotyczy połączenia
    await client.patch(f"/api/credentials/{cred['id']}", json={"name": "Inna nazwa"})
    await _tick(container)
    assert len(seen) == 1 and await _uses(container) == 1

    secret = {
        "basic": {"username": "abpm", "password": "nowe"},
        "bearer": {"token": "nowe"},
        "oauth2_client_credentials": {"client_id": "abpm", "client_secret": "nowe"},
    }[kind]
    r = await client.put(f"/api/credentials/{cred['id']}/secret", json={"secret": secret})
    assert r.status_code == 200, r.text
    for _ in range(3):
        await _tick(container)
    assert len(seen) == 2 and await _uses(container) == 2
    await container.triggers.shutdown()


async def test_changed_token_address_restarts_consumer(client, container, seen):
    cred = await _cred(client, kind="oauth2_client_credentials")
    await _service(client, "kafka", cred["id"])
    await _tick(container)
    r = await client.put(
        f"/api/credentials/{cred['id']}/secret",
        json={"secret": {}, "meta": {"token_url": "https://idp.example/inny"}},
    )
    assert r.status_code == 200, r.text
    await _tick(container)
    assert len(seen) == 2
    await container.triggers.shutdown()


async def test_oauth_token_renewal_neither_restarts_nor_audits(
    client, container, seen, monkeypatch
):
    """Token OAuth2 żyje w pamięci: konsument dostaje świeży przy każdym pytaniu, bez zmiany poświadczenia."""
    issued: list[str] = []

    async def fetch(cred, http):
        issued.append(cred.secret["client_secret"])
        return f"token-{len(issued)}", 0

    monkeypatch.setattr(container.triggers.tokens, "_fetch", fetch)
    cred = await _cred(client, kind="oauth2_client_credentials")
    await _service(client, "kafka", cred["id"])
    await _tick(container)
    assert await seen[0]["_token"]() == "token-1"
    container.triggers.tokens.clear()  # wygaśnięcie
    assert await seen[0]["_token"]() == "token-2"
    await _tick(container)
    assert len(seen) == 1 and await _uses(container) == 1
    await container.triggers.shutdown()


async def test_emptied_and_removed_credential_stop_consumer_with_an_error(client, container, seen):
    cred = await _cred(client)
    sid = await _service(client, "kafka", cred["id"])
    await _tick(container)

    async def listener() -> dict:
        return (await client.get(f"/api/trigger-services/{sid}")).json()["listener"]

    for stmt, text in (
        (update(Credential).values(ciphertext=""), "nie ma jeszcze sekretu"),
        (delete(Credential), "usunięte"),
    ):
        async with container.db.sessionmaker() as s:
            await s.execute(stmt)
            await s.commit()
        await _tick(container)
        state = await listener()
        assert state["state"] == "error" and text in state["error"]
        assert sid not in container.triggers._consumers
    assert await _uses(container) == 1


async def test_unreadable_secret_shows_error_without_audit(client, container, seen):
    cred = await _cred(client)
    sid = await _service(client, "kafka", cred["id"])
    async with container.db.sessionmaker() as s:
        await s.execute(update(Credential).values(ciphertext="zepsute"))
        await s.commit()
    for _ in range(2):
        await _tick(container)
    state = (await client.get(f"/api/trigger-services/{sid}")).json()["listener"]
    assert state["state"] == "error" and "Nie można odczytać" in state["error"]
    assert not seen and await _uses(container) == 0
