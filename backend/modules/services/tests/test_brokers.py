# SPDX-License-Identifier: LicenseRef-ABPM
"""Usługa zewnętrzna publikująca do tematu Kafki albo exchange RabbitMQ (atrapa brokera zamiast sieci)."""

from __future__ import annotations

from typing import Any, ClassVar

import pytest
from sqlalchemy import select

from app.core.errors import DomainError
from modules.audit import AuditLog
from modules.services.brokers import BrokerPublisher, clean_address

ORDER_SCHEMA = {
    "type": "object",
    "required": ["id"],
    "properties": {"id": {"type": "string"}, "items": {"type": "array"}},
}


class _FakeClient:
    """Broker w pamięci: zapisuje wysyłki, zna wybrane tematy i exchange."""

    sent: ClassVar[list[dict[str, Any]]] = []
    configs: ClassVar[list[dict[str, Any]]] = []
    starts: ClassVar[int] = 0
    known: ClassVar[set[str]] = {"orders"}
    fail_next: ClassVar[bool] = False

    def __init__(self, kind: str, cfg: dict[str, Any]) -> None:
        self.kind, self.cfg = kind, cfg
        self.connection: Any = object()
        _FakeClient.configs.append(cfg)

    async def start(self) -> None:
        _FakeClient.starts += 1

    async def send(self, *args: Any) -> dict[str, Any]:
        if _FakeClient.fail_next:
            _FakeClient.fail_next = False
            raise ConnectionError("broker zerwał połączenie")
        if self.kind == "kafka":
            topic, value, key, headers = args
            _FakeClient.sent.append(
                {"topic": topic, "value": value, "key": key, "headers": headers}
            )
            return {"partition": 0, "offset": len(_FakeClient.sent) - 1}
        exchange, routing_key, value, message_id, headers = args
        _FakeClient.sent.append(
            {
                "exchange": exchange,
                "routing_key": routing_key,
                "value": value,
                "message_id": message_id,
                "headers": headers,
            }
        )
        return {"exchange": exchange, "routing_key": routing_key}

    async def topics(self) -> set[str]:
        return set(_FakeClient.known)

    async def check(self, exchanges: list[str]) -> None:
        for name in exchanges:
            if name not in _FakeClient.known:
                raise DomainError("services.broker_exchange", f"Exchange „{name}” nie istnieje.")

    async def stop(self) -> None:
        self.connection = None


def _fake(container) -> None:
    _FakeClient.sent, _FakeClient.configs, _FakeClient.starts = [], [], 0
    _FakeClient.known, _FakeClient.fail_next = {"orders"}, False
    container.services.brokers = BrokerPublisher(factory=_FakeClient, policy=container.http.policy)


async def _kafka_service(client, **extra) -> dict:
    r = await client.post(
        "/api/services",
        json={
            "name": "Zamówienia Kafka",
            "base_url": "k1:9092, k2:9092",
            "broker": {"kind": "kafka", "tls": False},
            **extra,
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def _publish_op(**broker) -> dict:
    return {
        "title": "Wyślij zamówienie",
        "protocol": "kafka",
        "broker": {"topic": "orders", "key_field": "id", **broker},
        "body_schema": ORDER_SCHEMA,
    }


def test_broker_address_rules():
    assert clean_address("kafka", " k1:9092 , k2:9093") == "kafka://k1:9092,k2:9093"
    assert clean_address("rabbitmq", "amqps://mq.example.com/vh") == "amqps://mq.example.com/vh"
    for kind, bad in (
        ("kafka", "k1"),
        ("kafka", "http://k1:9092"),
        ("rabbitmq", "http://mq"),
        ("rabbitmq", "amqp://user:pass@mq"),
    ):
        with pytest.raises(DomainError):
            clean_address(kind, bad)


async def test_destination_creates_publish_operation_right_away(client, container):
    _fake(container)
    svc = await _kafka_service(client, broker={"kind": "kafka", "destination": "orders"})
    [op] = svc["operations"]
    assert op["name"] == "publikuj" and op["protocol"] == "kafka"
    assert op["broker"]["topic"] == "orders" and op["enabled"] is True
    r = await client.post(
        "/api/services",
        json={
            "name": "Kolejka zamówień",
            "base_url": "amqp://mq",
            "broker": {"kind": "rabbitmq", "destination": "orders"},
        },
    )
    assert r.status_code == 201, r.text
    [op] = r.json()["operations"]
    assert op["protocol"] == "amqp" and op["broker"]["routing_key"] == "orders"
    assert op["broker"]["exchange"] == ""
    r = await client.post(
        f"/api/services/{svc['id']}/operations/publikuj/call",
        json={"args": {"body": {"id": "Z-1"}}},
    )
    assert r.status_code == 200, r.text
    assert _FakeClient.sent[-1]["topic"] == "orders"


async def test_kafka_service_publishes_with_key_from_message_and_audit(client, container):
    _fake(container)
    svc = await _kafka_service(client)
    assert svc["format"] == "kafka" and svc["base_url"] == "kafka://k1:9092,k2:9092"
    assert svc["settings"]["broker"] == {"kind": "kafka", "tls": False, "sasl_mechanism": "PLAIN"}
    r = await client.post(
        f"/api/services/{svc['id']}/operations",
        json={"name": "send_order", "operation": _publish_op()},
    )
    assert r.status_code == 201, r.text
    op = r.json()["operations"][0]
    assert op["protocol"] == "kafka" and op["broker"]["topic"] == "orders"
    assert op["input_schema"]["required"] == ["body"] and "key" in op["input_schema"]["properties"]
    assert op["read_only"] is False

    r = await client.post(
        f"/api/services/{svc['id']}/operations/send_order/call",
        json={"args": {"body": {"id": "Z-7", "items": [1]}}},
    )
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["body"] == {
        "published": True,
        "topic": "orders",
        "partition": 0,
        "offset": 0,
        "key": "Z-7",
    }
    assert _FakeClient.sent[0]["key"] == b"Z-7"
    assert _FakeClient.sent[0]["value"] == b'{"id": "Z-7", "items": [1]}'
    # druga wysyłka korzysta z tego samego połączenia, klucz podany wprost wygrywa
    r = await client.post(
        f"/api/services/{svc['id']}/operations/send_order/call",
        json={"args": {"body": {"id": "Z-8"}, "key": "własny"}},
    )
    assert r.json()["body"]["key"] == "własny" and _FakeClient.starts == 1
    async with container.db.sessionmaker() as s:
        calls = list(await s.scalars(select(AuditLog).where(AuditLog.action == "service.call")))
    assert len(calls) == 2 and calls[0].data["published"]["topic"] == "orders"


async def test_bad_message_is_rejected_before_sending_and_audited(client, container):
    _fake(container)
    svc = await _kafka_service(client)
    await client.post(
        f"/api/services/{svc['id']}/operations",
        json={"name": "send_order", "operation": _publish_op()},
    )
    for args, text in (
        ({"body": {"items": []}}, "brak pola id"),
        ({"body": {"id": 5}}, "id: oczekiwano tekstu"),
        ({"body": "tekst"}, "oczekiwano obiektu"),
        ({}, "Podaj treść"),
        ({"body": {"id": "1"}, "inne": 1}, "Nieznany argument"),
    ):
        r = await client.post(
            f"/api/services/{svc['id']}/operations/send_order/call", json={"args": args}
        )
        assert r.status_code == 422 and text in r.json()["error"]["message"], (args, r.text)
    assert _FakeClient.sent == []
    async with container.db.sessionmaker() as s:
        calls = list(await s.scalars(select(AuditLog).where(AuditLog.action == "service.call")))
    assert {c.outcome for c in calls} == {"failure"} and calls[0].data["error"]


async def test_broker_failure_drops_connection_and_next_call_reconnects(client, container):
    _fake(container)
    svc = await _kafka_service(client)
    await client.post(
        f"/api/services/{svc['id']}/operations",
        json={"name": "send_order", "operation": _publish_op()},
    )
    _FakeClient.fail_next = True
    url = f"/api/services/{svc['id']}/operations/send_order/call"
    r = await client.post(url, json={"args": {"body": {"id": "1"}}})
    assert r.status_code == 502 and "zerwał" in r.json()["error"]["message"]
    r = await client.post(url, json={"args": {"body": {"id": "1"}}})
    assert r.status_code == 200 and _FakeClient.starts == 2


async def test_mock_does_not_publish(client, container):
    _fake(container)
    svc = await _kafka_service(client)
    await client.post(
        f"/api/services/{svc['id']}/operations",
        json={"name": "send_order", "operation": _publish_op()},
    )
    settings = {**svc["settings"], "mock": True}
    r = await client.patch(f"/api/services/{svc['id']}", json={"settings": settings})
    assert r.status_code == 200, r.text
    r = await client.post(
        f"/api/services/{svc['id']}/operations/send_order/call",
        json={"args": {"body": {"id": "1"}}},
    )
    assert r.json()["mock"] is True and r.json()["body"]["published"] is False
    assert _FakeClient.sent == []


async def test_connection_test_checks_topics_of_operations(client, container):
    _fake(container)
    svc = await _kafka_service(client)
    await client.post(
        f"/api/services/{svc['id']}/operations",
        json={"name": "send_order", "operation": _publish_op()},
    )
    r = await client.post(f"/api/services/{svc['id']}/test")
    assert r.json()["ok"] is True
    await client.post(
        f"/api/services/{svc['id']}/operations",
        json={"name": "send_other", "operation": _publish_op(topic="brak")},
    )
    r = await client.post(f"/api/services/{svc['id']}/test")
    assert r.json()["ok"] is False and "brak" in r.json()["message"]


async def test_protocol_must_match_service_kind(client, container):
    _fake(container)
    svc = await _kafka_service(client)
    rest = {"title": "Lista", "method": "GET", "path": "/x"}
    r = await client.post(
        f"/api/services/{svc['id']}/operations", json={"name": "lista", "operation": rest}
    )
    assert r.status_code == 422
    http = await client.post(
        "/api/services", json={"name": "Zwykła", "base_url": "https://api.example.com"}
    )
    r = await client.post(
        f"/api/services/{http.json()['id']}/operations",
        json={"name": "send_order", "operation": _publish_op()},
    )
    assert r.status_code == 422
    bad = await client.post(
        "/api/services",
        json={"name": "Zła", "base_url": "https://k:9092", "broker": {"kind": "kafka"}},
    )
    assert bad.status_code == 422


async def test_rabbit_publishes_to_exchange_with_message_id_and_login_credential(client, container):
    _fake(container)
    _FakeClient.known = {"zamowienia"}
    cred = await client.post(
        "/api/credentials",
        json={"name": "Rabbit", "kind": "basic", "secret": {"username": "abpm", "password": "s3"}},
    )
    r = await client.post(
        "/api/services",
        json={
            "name": "Zamówienia Rabbit",
            "base_url": "amqp://mq.example.com/",
            "credential_id": cred.json()["id"],
            "broker": {"kind": "rabbitmq"},
        },
    )
    assert r.status_code == 201, r.text
    svc = r.json()
    op = {
        "title": "Wyślij",
        "protocol": "amqp",
        "broker": {
            "exchange": "zamowienia",
            "routing_key": "nowe",
            "key_field": "id",
            "headers": {"x-source": "abpm"},
        },
    }
    r = await client.post(
        f"/api/services/{svc['id']}/operations", json={"name": "send", "operation": op}
    )
    assert r.status_code == 201, r.text
    r = await client.post(
        f"/api/services/{svc['id']}/operations/send/call", json={"args": {"body": {"id": "A1"}}}
    )
    assert r.status_code == 200, r.text
    assert r.json()["body"] == {
        "published": True,
        "exchange": "zamowienia",
        "routing_key": "nowe",
        "message_id": "A1",
    }
    sent = _FakeClient.sent[0]
    assert sent["message_id"] == "A1" and sent["headers"] == {"x-source": "abpm"}
    assert _FakeClient.configs[0]["sasl_plain_username"] == "abpm"
    assert _FakeClient.configs[0]["url"] == "amqp://mq.example.com/"
    assert (await client.post(f"/api/services/{svc['id']}/test")).json()["ok"] is True


async def test_broker_address_follows_outbound_policy(client, container):
    """Adres brokera podlega tym samym zasadom co adresy http (SSRF): loopback jest zablokowany."""
    _fake(container)
    svc = await _kafka_service(client, base_url="127.0.0.1:9092")
    added = await client.post(
        f"/api/services/{svc['id']}/operations",
        json={"name": "send_order", "operation": _publish_op()},
    )
    assert added.status_code == 201, added.text
    r = await client.post(
        f"/api/services/{svc['id']}/operations/send_order/call",
        json={"args": {"body": {"id": "Z-1", "items": [1]}}},
    )
    assert r.status_code == 422 and "zablokowany" in r.json()["error"]["message"]
    assert _FakeClient.starts == 0
