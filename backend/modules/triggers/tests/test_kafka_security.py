# SPDX-License-Identifier: LicenseRef-ABPM
"""Kafka: serwery, TLS i CA w usłudze wyzwalającej, uwierzytelnienie z poświadczenia ogólnego (A06): login i hasło
dają SASL PLAIN albo SCRAM, token albo OAuth2 dają SASL OAUTHBEARER."""

from __future__ import annotations

import asyncio
import ssl

import pytest

from app.core.errors import DomainError
from modules.triggers import service as trigger_service
from modules.triggers.service import kafka_security_options

BASE = {"bootstrap_servers": "k:9093", "topic": "t", "group_id": "g"}


async def _cred(client, password: str = "haslo-1", kind: str = "basic") -> dict:
    secret, meta = {
        "basic": ({"username": "abpm", "password": password}, {}),
        "bearer": ({"token": password}, {}),
        "api_key": ({"value": "x"}, {}),
        "oauth2_client_credentials": (
            {"client_id": "abpm", "client_secret": password},
            {"token_url": "https://idp.example/token"},
        ),
    }[kind]
    r = await client.post(
        "/api/credentials",
        json={"name": f"Kafka {kind} {password}", "kind": kind, "secret": secret, "meta": meta},
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _kafka(client, **extra) -> object:
    return await client.post(
        "/api/trigger-services",
        json={
            "name": "Kafka",
            "kind": "kafka",
            "event_name": "z_kafki",
            "config": {**BASE, **extra},
        },
    )


async def test_without_credential_and_tls_is_plaintext(client):
    r = await _kafka(client)
    assert r.status_code == 201
    assert r.json()["config"] == {**BASE, "tls": False}


async def test_credential_must_be_login_token_or_oauth(client):
    api_key = await _cred(client, kind="api_key")
    bad = await _kafka(client, credential_id=api_key["id"], tls=True)
    assert bad.status_code == 422 and "OAuth2" in bad.json()["error"]["message"]
    assert (await _kafka(client, credential_id="nie-ma", tls=True)).status_code == 404
    for kind in ("basic", "bearer", "oauth2_client_credentials"):
        cred = await _cred(client, kind=kind)
        ok = await _kafka(
            client, credential_id=cred["id"], sasl_mechanism="SCRAM-SHA-512", tls=True
        )
        assert ok.status_code == 201, ok.text
        assert ok.json()["config"]["sasl_mechanism"] == "SCRAM-SHA-512"
        await client.delete(f"/api/trigger-services/{ok.json()['id']}")


async def test_rejects_unknown_mechanism_and_bad_ca(client):
    cred = (await _cred(client))["id"]
    assert (await _kafka(client, credential_id=cred, sasl_mechanism="X")).status_code == 422
    assert (await _kafka(client, tls=True, ca_pem="to nie pem")).status_code == 422


async def test_plain_password_without_tls_is_refused_outside_this_host(client):
    """Hasło SASL PLAIN bez TLS idzie siecią otwartym tekstem, SCRAM go nie wysyła, broker lokalny nie wychodzi z hosta."""
    cred = (await _cred(client))["id"]
    bad = await _kafka(client, credential_id=cred)
    assert bad.status_code == 422 and "TLS" in bad.json()["error"]["message"]
    scram = await _kafka(client, credential_id=cred, sasl_mechanism="SCRAM-SHA-256")
    assert scram.status_code == 201, scram.text
    await client.delete(f"/api/trigger-services/{scram.json()['id']}")
    local = await _kafka(client, credential_id=cred, bootstrap_servers="localhost:9092")
    assert local.status_code == 201, local.text
    with pytest.raises(DomainError):
        kafka_security_options({"bootstrap_servers": "k:9093", "auth": "token", "_token": None})


async def test_credential_in_use_cannot_be_deleted(client):
    cred = await _cred(client)
    assert (await _kafka(client, credential_id=cred["id"], tls=True)).status_code == 201
    gone = await client.delete(f"/api/credentials/{cred['id']}")
    assert gone.status_code == 409 and "Kafka" in gone.text


class _Idle:
    async def start(self):
        return None

    async def stop(self):
        return None

    async def commit(self):
        return None

    def __aiter__(self):
        async def gen():
            await asyncio.sleep(3600)
            yield

        return gen()


async def test_consumer_gets_login_in_memory_and_restarts_on_password_change(client, container):
    seen: list[dict] = []

    def factory(cfg):
        seen.append(dict(cfg))
        return _Idle()

    container.triggers.consumer_factory = factory
    cred = await _cred(client)
    r = await _kafka(client, credential_id=cred["id"], sasl_mechanism="SCRAM-SHA-256")
    assert "haslo-1" not in str(r.json())
    await container.triggers.reconcile_consumers()
    await asyncio.sleep(0.2)
    options = kafka_security_options(seen[-1])
    assert options["security_protocol"] == "SASL_PLAINTEXT"
    assert options["sasl_mechanism"] == "SCRAM-SHA-256"
    assert options["sasl_plain_username"] == "abpm"
    assert options["sasl_plain_password"] == "haslo-1"
    stored = (await client.get(f"/api/trigger-services/{r.json()['id']}")).json()["config"]
    assert "sasl_plain_password" not in stored
    count = len(seen)
    await container.triggers.reconcile_consumers()
    await asyncio.sleep(0.1)
    assert len(seen) == count  # bez zmian = bez restartu
    await client.put(
        f"/api/credentials/{cred['id']}/secret",
        json={"secret": {"username": "abpm", "password": "haslo-2"}},
    )
    await container.triggers.reconcile_consumers()
    await asyncio.sleep(0.2)
    assert len(seen) == count + 1 and seen[-1]["sasl_plain_password"] == "haslo-2"
    await container.triggers.shutdown()


async def test_token_credential_gives_oauthbearer(client, container):
    seen: list[dict] = []

    def factory(cfg):
        seen.append(dict(cfg))
        return _Idle()

    container.triggers.consumer_factory = factory
    cred = await _cred(client, password="tok-1", kind="bearer")
    assert (await _kafka(client, credential_id=cred["id"], tls=True)).status_code == 201
    await container.triggers.reconcile_consumers()
    await asyncio.sleep(0.2)
    assert seen[-1]["auth"] == "token" and await seen[-1]["_token"]() == "tok-1"
    options = kafka_security_options(seen[-1])
    assert options["security_protocol"] == "SASL_SSL"
    assert options["sasl_mechanism"] == "OAUTHBEARER"
    assert await options["sasl_oauth_token_provider"].token() == "tok-1"
    await container.triggers.shutdown()


def test_security_options_for_aiokafka():
    assert kafka_security_options({"tls": False}) == {}
    tls = kafka_security_options({"tls": True})
    assert tls["security_protocol"] == "SSL" and isinstance(tls["ssl_context"], ssl.SSLContext)
    # dawny zapis z security_protocol
    legacy = kafka_security_options(
        {
            "security_protocol": "SASL_SSL",
            "sasl_mechanism": "PLAIN",
            "sasl_plain_username": "u",
            "sasl_plain_password": "p",
        }
    )
    assert legacy["security_protocol"] == "SASL_SSL" and legacy["sasl_plain_password"] == "p"


async def test_missing_topic_sets_error_state(client, container, monkeypatch):
    class _NoTopic(_Idle):
        async def topics(self):
            return {"inny"}

    monkeypatch.setattr(trigger_service, "RETRY_POLL_SECONDS", 0.05)
    container.triggers.retry_delay = 30
    attempts: list[int] = []

    def factory(cfg):
        attempts.append(1)
        return _NoTopic()

    container.triggers.consumer_factory = factory
    r = await _kafka(client)
    url = f"/api/trigger-services/{r.json()['id']}"
    await container.triggers.reconcile_consumers()
    await asyncio.sleep(0.3)
    # pojedyncza porażka to nadal łączenie, błąd dopiero po FAIL_LIMIT próbach z rzędu
    listener = (await client.get(url)).json()["listener"]
    assert listener["state"] == "connecting" and listener["error"] is None
    for _ in range(trigger_service.FAIL_LIMIT - 1):
        # ekran usług budzi czekającego konsumenta zamiast czekać 30 s
        assert (await client.post("/api/trigger-services/reconnect")).json()["woken"] == 1
        await asyncio.sleep(0.3)
    assert len(attempts) == trigger_service.FAIL_LIMIT
    listener = (await client.get(url)).json()["listener"]
    assert listener["state"] == "error" and "nie istnieje" in listener["error"]
    # kolejna prośba nie zasłania błędu łączeniem
    await client.post("/api/trigger-services/reconnect")
    assert (await client.get(url)).json()["listener"]["state"] == "error"
    await container.triggers.shutdown()
