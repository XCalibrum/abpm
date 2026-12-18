# SPDX-License-Identifier: LicenseRef-ABPM
"""Opcje webhooka dla dostawców zdarzeń na przykładzie Facebook Lead Ads: potwierdzenie adresu, podpis, rozbicie
paczki i duplikaty (dane zmyślone)."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json

from modules.triggers import inbound

SECRET = "tajny-app-secret"
VERIFY = {"challenge_param": "hub.challenge", "token_param": "hub.verify_token", "token": "moje"}


def _lead(lead_id: str) -> dict:
    return {"field": "leadgen", "value": {"leadgen_id": lead_id, "page_id": "789"}}


def _batch(*lead_ids: str) -> dict:
    return {"object": "page", "entry": [{"id": "789", "changes": [_lead(x)]} for x in lead_ids]}


async def _hook(client, config: dict) -> dict:
    r = await client.post(
        "/api/trigger-services",
        json={"name": "Leady", "kind": "webhook", "event_name": "lead", "config": config},
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _events(client, hook: dict) -> list[dict]:
    return (await client.get(f"/api/trigger-services/{hook['id']}/events")).json()["items"]


async def _secret(client, kind: str = "bearer") -> str:
    secret = {"token": SECRET} if kind == "bearer" else {"username": "a", "password": SECRET}
    r = await client.post("/api/credentials", json={"name": kind, "kind": kind, "secret": secret})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def test_address_is_confirmed_by_echoing_the_challenge(client):
    hook = await _hook(client, {"verify": VERIFY})
    query = {"hub.mode": "subscribe", "hub.verify_token": "moje", "hub.challenge": "1158201444"}
    r = await client.get(hook["hook_path"], params=query)
    assert r.status_code == 200 and r.text == "1158201444"
    assert r.headers["content-type"].startswith("text/plain")
    bad = await client.get(hook["hook_path"], params={**query, "hub.verify_token": "zle"})
    assert bad.status_code == 403
    events = await _events(client, hook)
    assert [e["status"] for e in events] == ["rejected", "verified"]
    assert "hub.verify_token" not in events[1]["payload"]  # token nie trafia do dziennika
    assert events[1]["payload"]["hub.challenge"] == "1158201444"
    assert [e["method"] for e in events] == ["GET", "GET"]
    assert (await client.get("/api/hooks/nieznany", params=query)).status_code == 404


async def test_address_without_verification_does_not_answer_get(client):
    hook = await _hook(client, {})
    assert (await client.get(hook["hook_path"], params={"hub.challenge": "1"})).status_code == 404


async def test_batch_is_split_and_repeated_delivery_is_ignored(client):
    config = {"split": "entry.changes", "dedupe": "value.leadgen_id", "response_status": 200}
    hook = await _hook(client, config)
    r = await client.post(hook["hook_path"], json=_batch("l1", "l2"))
    assert r.status_code == 200 and r.json()["events"] == 2 and not r.json()["duplicate"], r.text
    assert {e["method"] for e in await _events(client, hook)} == {"POST"}
    again = await client.post(hook["hook_path"], json=_batch("l2", "l1"))
    assert again.status_code == 200 and again.json()["duplicate"]
    await asyncio.sleep(0.2)
    events = await _events(client, hook)
    assert sorted(e["payload"]["value"]["leadgen_id"] for e in events) == ["l1", "l2"]
    assert sorted(e["source"] for e in events) == ["l1", "l2"]
    # pola startu procesu buduje się z pojedynczego elementu, także przy wklejonym całym żądaniu
    await client.put(
        f"/api/trigger-services/{hook['id']}/sample",
        json={"sample": {"kind": "json", "json": _batch("wzor")}},
    )
    sample = await client.get("/api/trigger-services/event-sample", params={"event": "lead"})
    assert sample.json()["payload"] == _lead("wzor")


async def test_batch_without_the_list_is_acknowledged_and_logged(client):
    hook = await _hook(client, {"split": "entry.changes", "response_status": 204})
    r = await client.post(hook["hook_path"], json={"object": "page"})
    assert r.status_code == 204 and not r.content
    events = await _events(client, hook)
    assert events[0]["status"] == "rejected" and "entry.changes" in events[0]["error"]


async def test_test_event_uses_the_same_split(client):
    hook = await _hook(client, {"split": "entry.changes"})
    r = await client.post(
        f"/api/trigger-services/{hook['id']}/test-event", json={"payload": _batch("t1", "t2")}
    )
    assert r.status_code == 202 and r.json()["events"] == 2, r.text


async def test_signature_is_required_when_configured(client):
    signature = {
        "header": "X-Hub-Signature-256",
        "prefix": "sha256=",
        "credential_id": await _secret(client),
    }
    hook = await _hook(client, {"signature": signature})
    body = json.dumps(_batch("l1")).encode()
    good = "sha256=" + hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
    headers = {"Content-Type": "application/json", "X-Hub-Signature-256": good}
    r = await client.post(hook["hook_path"], content=body, headers=headers)
    assert r.status_code == 202, r.text
    for wrong in ({}, {"X-Hub-Signature-256": "sha256=00"}):
        r = await client.post(hook["hook_path"], content=body, headers=wrong)
        assert r.status_code == 401
    assert [e["status"] for e in await _events(client, hook)].count("rejected") == 2
    used = await client.delete(f"/api/credentials/{signature['credential_id']}")
    assert used.status_code == 409 and "Leady" in used.text


async def test_wrong_options_are_refused(client):
    basic = await _secret(client, "basic")
    for config in (
        {"verify": {"token_param": "a", "token": "b"}},
        {"verify": {"challenge_param": "c", "token": "b"}},
        {"signature": {"header": "X-Sig"}},
        {"signature": {"header": "X-Sig", "credential_id": basic}},
        {"response_status": 201},
    ):
        r = await client.post(
            "/api/trigger-services",
            json={"name": "Zle", "kind": "webhook", "event_name": "x", "config": config},
        )
        assert r.status_code == 422, (config, r.text)


def test_split_and_signature_helpers():
    payload = {"a": [{"b": [1, 2]}, {"b": []}, {"c": 1}]}
    assert inbound.split_items(payload, "a.b") == [{"value": 1}, {"value": 2}]
    assert inbound.split_items(payload, "") == [payload]
    assert inbound.split_items(payload, "brak") == []
    base = {"algorithm": "sha1", "encoding": "base64", "prefix": ""}
    assert not inbound.signature_ok(base, "", b"x", "cokolwiek")
    assert not inbound.signature_ok(base, "s", b"x", "zażółć")


def test_signature_with_timestamp_rejects_old_requests():
    """Podpis z czasem (jak Stripe albo Slack): nagranego żądania nie da się powtórzyć po 5 minutach."""
    import hashlib
    import hmac as hm

    sig = inbound.clean(
        {"signature": {"header": "X-Sig", "credential_id": "c" * 36, "timestamp_header": "X-Ts"}}
    )["signature"]
    body, now = b'{"a":1}', 1_800_000_000
    good = hm.new(b"s", f"{now}.".encode() + body, hashlib.sha256).hexdigest()
    assert inbound.signature_ok(sig, "s", body, good, str(now), now=now + 10)
    assert not inbound.signature_ok(sig, "s", body, good, str(now), now=now + 301)
    assert not inbound.signature_ok(sig, "s", body, good, "", now=now)
    slack = {**sig, "timestamp_format": "slack", "prefix": "v0="}
    mac = hm.new(b"s", f"v0:{now}:".encode() + body, hashlib.sha256).hexdigest()
    assert inbound.signature_ok(slack, "s", body, f"v0={mac}", str(now), now=now)
