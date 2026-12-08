# SPDX-License-Identifier: LicenseRef-ABPM
"""Wyzwalacz RabbitMQ (etap 8, D6) na atrapie połączenia: potwierdzenie po zapisie, odrzucenie bez ponowienia
z audytem, ponowne łączenie, test połączenia i walidacja konfiguracji."""

from __future__ import annotations

import asyncio
from typing import ClassVar

from sqlalchemy import select

from modules.audit import AuditLog
from modules.triggers.models import TriggerEvent, TriggerService
from modules.triggers.tests.test_triggers import INPUTS, _setup

CFG = {
    "url": "amqp://rabbit:5672/",
    "queue": "zamowienia",
    "exchange": "abpm",
    "routing_key": "nowe",
}


class _Msg:
    def __init__(self, body: bytes, message_id: str | None):
        self.body, self.message_id = body, message_id
        self.acked = self.rejected = False

    async def ack(self):
        self.acked = True

    async def reject(self):
        self.rejected = True


class _FakeRabbit:
    """Pierwsze połączenie zrywa się przy starcie (ponowienie), drugie oddaje wiadomości."""

    starts = 0
    seen_cfg: ClassVar[dict] = {}

    def __init__(self, cfg, msgs, fail_first=True):
        self.cfg, self.msgs, self.fail_first = cfg, msgs, fail_first
        type(self).seen_cfg = cfg

    async def start(self):
        type(self).starts += 1
        if self.fail_first and type(self).starts == 1:
            raise ConnectionError("Brak połączenia z rabbit:5672")

    async def stop(self):
        return None

    async def check(self):
        if "zly" in self.cfg["queue"]:
            raise ConnectionError("NOT_FOUND - no queue")

    def __aiter__(self):
        async def gen():
            for m in self.msgs:
                yield m
            await asyncio.Event().wait()  # połączenie trwa, aż konsument zostanie zatrzymany

        return gen()


async def _events(container) -> list[TriggerEvent]:
    async with container.db.sessionmaker() as s:
        return list(await s.scalars(select(TriggerEvent).order_by(TriggerEvent.received_at)))


async def test_rabbit_messages_acked_after_storing_and_bad_one_rejected_with_audit(
    client, container
):
    # krótki odstęp ponownego łączenia (bez podmiany asyncio.sleep, która przyspiesza też pętle w tle)
    container.triggers.retry_delay = 0.01
    await _setup(client, container, {"kind": "event", "event": "z_rabbita"}, INPUTS)
    msgs = [
        _Msg(b'{"klient": "ACME"}', "m1"),
        _Msg(b'{"klient": "ACME"}', "m1"),  # ponowna dostawa tej samej wiadomości
        _Msg(b"to nie json", "m2"),
        _Msg(b'["lista"]', None),
    ]
    _FakeRabbit.starts = 0
    container.triggers.rabbit_factory = lambda cfg: _FakeRabbit(cfg, msgs)
    r = await client.post(
        "/api/trigger-services",
        json={"name": "Rabbit", "kind": "rabbitmq", "event_name": "z_rabbita", "config": CFG},
    )
    assert r.status_code == 201, r.text
    assert r.json()["config"] == {**CFG, "prefetch": 10}
    await container.triggers.reconcile_consumers()
    for _ in range(60):
        await _real_sleep(0.05)
        if all(m.acked or m.rejected for m in msgs):
            break
    events = await _events(container)
    # wiadomość spoza JSON zostaje w dzienniku jako odrzucona (ślad), proces z niej nie startuje
    assert [(e.dedupe_key, e.status) for e in events][1][1] == "rejected"
    assert events[1].payload == {"value": "to nie json"}
    assert "JSON" in (events[1].error or "")
    assert [e.dedupe_key for e in events] == ["amqp:m1", None, None]
    assert events[2].payload == {"value": ["lista"]}
    assert [m.acked for m in msgs] == [True, True, False, True]
    assert msgs[2].rejected is True
    assert _FakeRabbit.starts == 2  # pierwsze połączenie zerwane, drugie działa
    assert _FakeRabbit.seen_cfg["prefetch"] == 10
    async with container.db.sessionmaker() as s:
        svc = await s.scalar(select(TriggerService))
        assert svc.last_error is None  # błąd skasowany po udanym połączeniu
        assert svc.listener_state == "connected"
        svc_id = svc.id
        rejected = list(
            await s.scalars(select(AuditLog).where(AuditLog.action == "trigger.message_rejected"))
        )
    assert len(rejected) == 1 and rejected[0].data["message_id"] == "m2"
    r = await client.get(f"/api/trigger-services/{svc_id}")
    assert r.json()["listener"]["state"] == "connected"
    r = await client.post(f"/api/trigger-services/{svc_id}/stop")
    assert r.status_code == 200 and r.json()["listener"]["state"] == "stopped"
    assert r.json()["enabled"] is False
    await container.triggers.reconcile_consumers()
    assert svc_id not in container.triggers._consumers
    r = await client.post(f"/api/trigger-services/{svc_id}/start")
    assert r.json()["listener"]["state"] == "connecting"
    await container.triggers.shutdown()


async def test_rabbit_config_validation_and_connection_check(client, container):
    container.triggers.rabbit_factory = lambda cfg: _FakeRabbit(cfg, [], fail_first=False)
    for bad in (
        {"url": "http://rabbit", "queue": "q"},
        {"url": "amqp://rabbit", "queue": ""},
        {"url": "amqp://user:haslo@rabbit/", "queue": "q"},
    ):
        r = await client.post(
            "/api/trigger-services",
            json={"name": "R", "kind": "rabbitmq", "event_name": "e", "config": bad},
        )
        assert r.status_code == 422, bad
    ok = await client.post("/api/trigger-services/check-rabbitmq", json={"config": CFG})
    assert ok.status_code == 200 and ok.json() == {"ok": True}
    bad = await client.post(
        "/api/trigger-services/check-rabbitmq", json={"config": {**CFG, "queue": "zly"}}
    )
    assert bad.status_code == 422
    assert "Nie udało się połączyć z kolejką" in bad.json()["error"]["message"]


_real_sleep = asyncio.sleep
