# SPDX-License-Identifier: LicenseRef-ABPM
"""Telefon (XBPM Mobile): logowanie ze stałym adresem zwrotnym, kanał ``mobile``, funkcje i powiadomienia push."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import select

from modules import human
from modules.engine import ProcessRun
from modules.external_api import push
from modules.external_api.clients import MOBILE_REDIRECT
from modules.external_api.models import ExtPushDevice, ExtPushWatch
from modules.external_api.tests.helpers import (
    CHALLENGE,
    VERIFIER,
    bearer,
    enable,
    login,
    process,
    query_of,
)
from modules.identity import resolve_principal
from modules.runtime import RunOutcome, RunSpec

MOBILE = {"client_id": "xbpm-mobile", "redirect_uri": MOBILE_REDIRECT}
ALL = "processes.read runs.start runs.read tasks.read tasks.decide files.write agents.chat"
TOKEN = "ExponentPushToken[abcdefghij0123456789]"
PUSH_ON = {"external_api.mobile.push": True, "external_api.mobile.tasks": True}


class Echo:
    name = "echo"

    async def run(self, spec: RunSpec, on_event, cancel) -> RunOutcome:  # type: ignore[no-untyped-def]
        return RunOutcome("succeeded", 0, result={"result": "Gotowe"})


@pytest.fixture(autouse=True)
def echo(container) -> None:
    container.runs.runtime = Echo()


async def _mobile_login(client, scope: str = ALL) -> dict[str, str]:
    r = await client.post(
        "/api/ext/oauth/authorize",
        json={
            "response_type": "code",
            "scope": scope,
            "state": "stan-123",
            "code_challenge": CHALLENGE,
            "code_challenge_method": "S256",
            "approve": True,
            **MOBILE,
        },
    )
    assert r.status_code == 200, r.text
    url = r.json()["redirect"]
    assert url.startswith(MOBILE_REDIRECT + "?")
    t = await client.post(
        "/api/ext/oauth/token",
        data={
            "grant_type": "authorization_code",
            "code": query_of(url)["code"],
            "code_verifier": VERIFIER,
            **MOBILE,
        },
    )
    assert t.status_code == 200, t.text
    return bearer(t.json())


class Sent:
    def __init__(self, tickets: list[dict[str, Any]] | None = None) -> None:
        self.messages: list[dict[str, Any]] = []
        self.tickets = tickets

    async def __call__(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        self.messages.extend(messages)
        return self.tickets or [{"status": "ok"} for _ in messages]


async def _tick(container, send: Sent) -> int:
    async with container.db.sessionmaker() as s:
        return await push.tick(s, send)


async def test_mobile_signs_in_only_with_its_fixed_address(client):
    await enable(client)
    r = await client.post(
        "/api/ext/oauth/request",
        json={
            "response_type": "code",
            "state": "s",
            "code_challenge": "x" * 43,
            "code_challenge_method": "S256",
            **MOBILE,
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["redirect_host"] == "pl.calibrum.xbpm"
    assert r.json()["client"]["name"] == "XBPM w telefonie"
    # adres loopback pulpitu nie przechodzi dla telefonu, ani inny schemat
    for uri in ("http://127.0.0.1:5000/callback", "pl.calibrum.xbpm:/inny", "zly.schemat:/oauth"):
        r = await client.post(
            "/api/ext/oauth/request",
            json={
                "response_type": "code",
                "state": "s",
                "client_id": "xbpm-mobile",
                "redirect_uri": uri,
            },
        )
        assert "redirect" not in r.json(), uri
    h = await _mobile_login(client)
    me = (await client.get("/api/ext/v1/me", headers=h)).json()
    assert me["client"] == "xbpm-mobile"
    assert me["features"] == {
        "tasks": False,
        "files": False,
        "agents": False,
        "push": False,
        "pilot": False,
        "tester": False,
    }


async def test_mobile_sees_only_mobile_channel_processes(client):
    await enable(client)
    mobile = await process(client, "Na telefon", [{"kind": "mobile", "input_key": "tekst"}])
    await process(client, "Na pulpit", [{"kind": "desktop", "input_key": "tekst"}])
    h = await _mobile_login(client)
    items = (await client.get("/api/ext/v1/processes", headers=h)).json()["items"]
    assert [p["id"] for p in items] == [mobile]
    await enable(client, **{"external_api.channels.mobile": False})
    assert (await client.get("/api/ext/v1/processes", headers=h)).json()["items"] == []
    # pulpit nie widzi procesu telefonu
    desk = bearer(await login(client))
    names = [
        p["name"] for p in (await client.get("/api/ext/v1/processes", headers=desk)).json()["items"]
    ]
    assert names == ["Na pulpit"]


async def test_push_registration_needs_the_switch_and_a_valid_token(client, container):
    await enable(client)
    h = await _mobile_login(client)
    body = {"token": TOKEN, "platform": "ios", "locale": "en-US"}
    assert (await client.put("/api/ext/v1/push", json=body, headers=h)).status_code == 404
    await enable(client, **PUSH_ON)
    assert (await client.get("/api/ext/v1/me", headers=h)).json()["features"]["push"] is True
    bad = {**body, "token": "nie-token"}
    assert (await client.put("/api/ext/v1/push", json=bad, headers=h)).status_code == 422
    assert (await client.put("/api/ext/v1/push", json=body, headers=h)).status_code == 204
    # pulpit nie rejestruje telefonu
    desk = bearer(await login(client))
    assert (await client.put("/api/ext/v1/push", json=body, headers=desk)).status_code == 404
    async with container.db.sessionmaker() as s:
        devices = list(await s.scalars(select(ExtPushDevice)))
    assert [(d.token, d.platform, d.locale) for d in devices] == [(TOKEN, "ios", "en")]
    assert (await client.delete("/api/ext/v1/push", headers=h)).status_code == 204
    async with container.db.sessionmaker() as s:
        assert list(await s.scalars(select(ExtPushDevice))) == []


async def test_new_task_with_notify_is_pushed_once(client, container):
    await enable(client, **PUSH_ON)
    h = await _mobile_login(client)
    await client.put("/api/ext/v1/push", json={"token": TOKEN, "platform": "android"}, headers=h)
    send = Sent()
    # pierwszy przegląd tylko zapamiętuje stan
    assert await _tick(container, send) == 0
    async with container.db.sessionmaker() as s:
        me = await resolve_principal(s)
        for title, notify in (("Odhacz raport", True), ("Ciche zadanie", False)):
            await human.create(
                s,
                owner_id=me.user_id,
                run_id="r1",
                step_id=title,
                kind="ack",
                title=title,
                notify=notify,
            )
        await s.commit()
    assert await _tick(container, send) == 1
    msg = send.messages[0]
    assert msg["to"] == TOKEN and msg["title"] == "Nowe zadanie" and msg["body"] == "Odhacz raport"
    assert msg["data"]["type"] == "task" and msg["badge"] == 2
    assert await _tick(container, send) == 0
    # wyłączone push: nic nie wychodzi
    await enable(client, **{"external_api.mobile.push": False})
    async with container.db.sessionmaker() as s:
        me = await resolve_principal(s)
        await human.create(
            s, owner_id=me.user_id, run_id="r2", step_id="x", kind="ack", title="Inne", notify=True
        )
        await s.commit()
    assert await _tick(container, send) == 0


async def test_run_started_on_the_phone_is_pushed_when_done(client, container):
    await enable(client, **PUSH_ON)
    pid = await process(client, "Streszczenie", [{"kind": "mobile", "input_key": "tekst"}])
    h = await _mobile_login(client)
    await client.put("/api/ext/v1/push", json={"token": TOKEN, "platform": "ios"}, headers=h)
    r = await client.post(
        "/api/ext/v1/runs", json={"process_id": pid, "text": "Długi tekst"}, headers=h
    )
    assert r.status_code == 201, r.text
    run_id = r.json()["id"]
    async with container.db.sessionmaker() as s:
        assert await s.get(ExtPushWatch, (run_id, (await s.scalar(select(ExtPushDevice))).grant_id))
        run = await s.get(ProcessRun, run_id)
        run.status = "running"
        await s.commit()
    send = Sent()
    await _tick(container, send)
    assert [m for m in send.messages if m["data"]["type"] == "run"] == []
    async with container.db.sessionmaker() as s:
        run = await s.get(ProcessRun, run_id)
        run.status = "succeeded"
        await s.commit()
    await _tick(container, send)
    runs = [m for m in send.messages if m["data"]["type"] == "run"]
    assert len(runs) == 1 and runs[0]["title"] == "Proces zakończony"
    assert runs[0]["data"]["id"] == run_id
    async with container.db.sessionmaker() as s:
        assert list(await s.scalars(select(ExtPushWatch))) == []


async def test_unknown_device_and_revoked_grant_are_forgotten(client, container):
    await enable(client, **PUSH_ON)
    h = await _mobile_login(client)
    await client.put("/api/ext/v1/push", json={"token": TOKEN, "platform": "ios"}, headers=h)
    await _tick(container, Sent())
    async with container.db.sessionmaker() as s:
        me = await resolve_principal(s)
        await human.create(
            s, owner_id=me.user_id, run_id="r1", step_id="a", kind="ack", title="Nowe", notify=True
        )
        await s.commit()
    dead = Sent([{"status": "error", "details": {"error": "DeviceNotRegistered"}}])
    assert await _tick(container, dead) == 1
    async with container.db.sessionmaker() as s:
        assert list(await s.scalars(select(ExtPushDevice))) == []
    # usunięcie zgody usuwa urządzenie
    await client.put("/api/ext/v1/push", json={"token": TOKEN, "platform": "ios"}, headers=h)
    grants = (await client.get("/api/ext/grants")).json()
    gid = next(
        g["id"]
        for g in (grants["items"] if isinstance(grants, dict) else grants)
        if g["client_id"] == "xbpm-mobile"
    )
    assert (await client.delete(f"/api/ext/grants/{gid}")).status_code == 204
    async with container.db.sessionmaker() as s:
        assert list(await s.scalars(select(ExtPushDevice))) == []


async def test_agents_have_a_separate_mobile_switch(client):
    await enable(
        client, **{"external_api.mobile.agents": True, "external_api.desktop.agents": True}
    )
    for name, flags in (("Telefon", {"mobile": True}), ("Pulpit", {"desktop": True})):
        r = await client.post("/api/agents", json={"name": name, "role": name, **flags})
        assert r.status_code == 201, r.text
    h = await _mobile_login(client)
    names = [a["name"] for a in (await client.get("/api/ext/v1/agents", headers=h)).json()["items"]]
    assert names == ["Telefon"]
    desk = bearer(await login(client, scope=ALL))
    names = [
        a["name"] for a in (await client.get("/api/ext/v1/agents", headers=desk)).json()["items"]
    ]
    assert names == ["Pulpit"]
