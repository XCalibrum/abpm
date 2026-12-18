# SPDX-License-Identifier: LicenseRef-ABPM
"""Bezpieczeństwo API zewnętrznego i OAuth użytkownika (``external_api``, todo/plugin-PLAN.md, Etap 0).

Aplikacja widzi i uruchamia tylko to, co osoba widzi w XBPM, i tylko procesy z kanałem aplikacji. Token ma zakres,
który zawęża uprawnienia osoby. Odebrana zgoda, powtórnie użyty kod i podmieniony adres zwrotny nic nie dają.
Przez most przechodzą tylko trasy aplikacji, nigdy ekran zgody.
"""

from __future__ import annotations

import asyncio
import time

from sqlalchemy import delete, select

from modules import triggers
from modules.external_api import api as ext_api
from modules.external_api import router as ext_router
from modules.external_api.models import ExtGrant
from modules.external_api.tests.helpers import (
    DESKTOP,
    REDIRECT,
    auth_body,
    bearer,
    code_for,
    enable,
    exchange,
    login,
    process,
)
from modules.external_api.tests.test_oauth_flow import Echo
from tests.test_security_access import _as, _user

DESKTOP_CH = [{"kind": "desktop", "input_key": "tekst"}]


async def _ann_process_and_bob(client, container, channels=DESKTOP_CH) -> tuple[str, str, str]:
    """Ania ma prywatny proces z kanałem pulpitu. Zwraca (ania, bartek, proces)."""
    await enable(client)
    ann = await _user(client, "ania", ["process_author"])
    bob = await _user(client, "bartek", ["process_author"])
    await _as(client, container, ann)
    pid = await process(client, "Proces Ani", channels)
    return ann, bob, pid


async def test_foreign_private_process_is_invisible_to_app(client, container):
    _, bob, pid = await _ann_process_and_bob(client, container)
    await _as(client, container, bob)
    tokens = await login(client)
    listed = await client.get("/api/ext/v1/processes", headers=bearer(tokens))
    assert listed.json()["items"] == []
    start = await client.post(
        "/api/ext/v1/runs", json={"process_id": pid, "text": "x"}, headers=bearer(tokens)
    )
    assert start.status_code == 404


async def test_process_without_app_channel_cannot_be_started(client, container):
    _ann, _, _ = await _ann_process_and_bob(client, container)
    other = await process(client, "Bez kanału", [])
    mail_only = await process(client, "Tylko poczta", [{"kind": "mail"}])
    tokens = await login(client)
    for pid in (other, mail_only):
        r = await client.post(
            "/api/ext/v1/runs", json={"process_id": pid, "text": "x"}, headers=bearer(tokens)
        )
        assert r.status_code == 404 and r.json()["error"]["code"] == "ext.channel"


async def test_token_scope_limits_what_app_can_do(client, container):
    _, _, pid = await _ann_process_and_bob(client, container)
    tokens = await login(client, scope="processes.read")
    assert (await client.get("/api/ext/v1/processes", headers=bearer(tokens))).status_code == 200
    start = await client.post(
        "/api/ext/v1/runs", json={"process_id": pid, "text": "x"}, headers=bearer(tokens)
    )
    assert start.status_code == 403 and "insufficient_scope" in start.headers["www-authenticate"]
    assert (await client.get("/api/ext/v1/runs", headers=bearer(tokens))).status_code == 403
    record = await client.get("/api/ext/v1/objects/o1/records/r1", headers=bearer(tokens))
    assert record.status_code == 403


async def test_user_without_run_permission_cannot_start_from_app(client, container):
    _, _, pid = await _ann_process_and_bob(client, container)
    await _as(client, container, None)
    auditor = await _user(client, "celina", ["auditor"])
    await _as(client, container, auditor)
    tokens = await login(client)
    r = await client.post(
        "/api/ext/v1/runs", json={"process_id": pid, "text": "x"}, headers=bearer(tokens)
    )
    assert r.status_code == 403


async def test_revoked_grant_stops_still_valid_access_token(client, container):
    await enable(client)
    tokens = await login(client)
    grant = (await client.get("/api/ext/grants")).json()["items"][0]["id"]
    await client.delete(f"/api/ext/grants/{grant}")
    r = await client.get("/api/ext/v1/processes", headers=bearer(tokens))
    assert r.status_code == 401 and r.headers["www-authenticate"].startswith("Bearer")


async def test_someone_elses_grant_cannot_be_revoked(client, container):
    _, bob, _ = await _ann_process_and_bob(client, container)
    await login(client)
    grant = (await client.get("/api/ext/grants")).json()["items"][0]["id"]
    await _as(client, container, bob)
    assert (await client.get("/api/ext/grants")).json()["items"] == []
    assert (await client.delete(f"/api/ext/grants/{grant}")).status_code == 404


async def test_redirect_uri_cannot_be_swapped(client):
    await enable(client, **{"external_api.redirects.xbpm-outlook": "https://addin.example.com/a"})
    code = await code_for(client)
    swapped = await exchange(client, code, redirect_uri="http://127.0.0.1:1/callback")
    assert swapped.status_code == 400 and swapped.json() == {"error": "invalid_grant"}
    for uri in ("https://addin.example.com/a/x", "https://addin.example.com/a?x=1", REDIRECT):
        r = await client.post(
            "/api/ext/oauth/authorize", json=auth_body(client_id="xbpm-outlook", redirect_uri=uri)
        )
        assert r.status_code == 400 and r.json()["error"]["code"] == "ext.bad_client", uri
    # klient bez adresów w Ustawieniach nie dostaje kodu wcale
    r = await client.post(
        "/api/ext/oauth/authorize",
        json=auth_body(client_id="xbpm-gmail", redirect_uri="https://script.google.com/x"),
    )
    assert r.status_code == 400


async def test_code_used_twice_revokes_tokens_issued_with_it(client):
    await enable(client)
    code = await code_for(client)
    first = await exchange(client, code)
    assert first.status_code == 200
    again = await exchange(client, code)
    assert again.status_code == 400 and again.json() == {"error": "invalid_grant"}
    assert (await client.get("/api/ext/v1/me", headers=bearer(first.json()))).status_code == 401


async def test_code_belongs_to_one_client(client):
    await enable(client, **{"external_api.redirects.xbpm-outlook": REDIRECT})
    code = await code_for(client)
    stolen = await exchange(client, code, client_id="xbpm-outlook")
    assert stolen.status_code == 400


async def test_token_for_other_audience_or_unsigned_is_rejected(client, container):
    await enable(client)
    tokens = await login(client)
    async with container.db.sessionmaker() as s:
        now = int(time.time())
        foreign = await triggers.sign_jwt(
            s, {"sub": "x", "aud": "jakas-usluga", "iat": now, "exp": now + 60}
        )
        await s.commit()
    for token in (foreign, "nie-jwt", tokens["refresh_token"]):
        r = await client.get("/api/ext/v1/me", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 401, token
    head, body, _ = tokens["access_token"].split(".")
    unsigned = await client.get(
        "/api/ext/v1/me", headers={"Authorization": f"Bearer {head}.{body}."}
    )
    assert unsigned.status_code == 401


async def test_session_cookie_does_not_open_ext_api(client):
    await enable(client)
    client.cookies.set("abpm_session", "cokolwiek")
    try:
        assert (await client.get("/api/ext/v1/me")).status_code == 401
    finally:
        client.cookies.clear()


async def test_foreign_run_is_not_readable_through_app(client, container):
    _ann, bob, pid = await _ann_process_and_bob(client, container)
    container.runs.runtime = Echo()
    r = await client.post("/api/process-runs", json={"process_id": pid, "values": {"tekst": "x"}})
    run_id = r.json()["id"]
    await container.engine.wait(run_id)
    await _as(client, container, bob)
    tokens = await login(client)
    assert (
        await client.get(f"/api/ext/v1/runs/{run_id}", headers=bearer(tokens))
    ).status_code == 404
    events = await client.get(f"/api/ext/v1/runs/{run_id}/events", headers=bearer(tokens))
    assert events.status_code == 404
    assert (await client.get("/api/ext/v1/runs", headers=bearer(tokens))).json()["items"] == []


async def test_bridge_passes_only_app_routes_and_only_when_allowed(client):
    await enable(client)
    tokens = await login(client)
    path = "/api/bridge/ext/v1/me"
    assert (await client.get(path, headers=bearer(tokens))).status_code == 404  # most wyłączony
    await enable(client, **{"triggers.bridge_enabled": True})
    assert (await client.get(path, headers=bearer(tokens))).status_code == 404  # API nie dla mostu
    await enable(client, **{"external_api.bridge": True})
    assert (await client.get(path, headers=bearer(tokens))).status_code == 200
    meta = await client.get("/api/bridge/.well-known/oauth-authorization-server")
    assert meta.status_code == 200
    for consent in ("/api/bridge/ext/oauth/request", "/api/bridge/ext/oauth/authorize"):
        assert (await client.post(consent, json=auth_body())).status_code in (404, 405)
    assert (await client.get("/api/bridge/ext/grants")).status_code in (404, 405)


async def test_token_endpoint_rejects_unknown_client_without_detail(client):
    await enable(client)
    r = await client.post(
        "/api/ext/oauth/token",
        data={"grant_type": "authorization_code", "client_id": "x", "code": "y"},
    )
    assert r.status_code == 401 and r.json() == {"error": "invalid_client"}
    assert DESKTOP not in r.text


async def test_parallel_exchange_of_one_code_gives_tokens_once(client, container):
    """Dwie równoczesne wymiany tego samego kodu (dwa węzły, PostgreSQL): tokeny dostaje najwyżej jedna, a zgoda
    wydana kodem przepada jak przy powtórnym użyciu."""
    await enable(client)
    code = await code_for(client)
    results = await asyncio.gather(exchange(client, code), exchange(client, code))
    assert sorted(r.status_code for r in results) == [200, 400]
    async with container.db.sessionmaker() as s:
        assert list(await s.scalars(select(ExtGrant))) == []


async def test_parallel_refresh_with_one_token_rotates_once(client):
    await enable(client)
    tokens = await login(client)
    data = {
        "grant_type": "refresh_token",
        "client_id": DESKTOP,
        "refresh_token": tokens["refresh_token"],
    }
    results = await asyncio.gather(
        client.post("/api/ext/oauth/token", data=data),
        client.post("/api/ext/oauth/token", data=data),
    )
    assert sorted(r.status_code for r in results) == [200, 400]


async def test_revoked_grant_ends_open_event_stream(client, container, monkeypatch):
    _ann, _bob, pid = await _ann_process_and_bob(client, container)
    container.runs.runtime = Echo()
    tokens = await login(client)
    run = (
        await client.post(
            "/api/ext/v1/runs", json={"process_id": pid, "text": "x"}, headers=bearer(tokens)
        )
    ).json()
    await container.engine.wait(run["id"])
    monkeypatch.setattr(ext_api, "TERMINAL", frozenset())
    monkeypatch.setattr(ext_router, "SSE_POLL", 0.01)
    real_get = ext_api.get_run
    calls = {"n": 0}

    async def get_and_revoke(s, p, run_id):
        calls["n"] += 1
        if calls["n"] == 3:  # strumień już działa: osoba odbiera dostęp w XBPM
            async with container.db.sessionmaker() as ss:
                await ss.execute(delete(ExtGrant))
                await ss.commit()
        return await real_get(s, p, run_id)

    monkeypatch.setattr(ext_api, "get_run", get_and_revoke)
    async with client.stream(
        "GET", f"/api/ext/v1/runs/{run['id']}/events", headers=bearer(tokens)
    ) as r:
        body = (await r.aread()).decode()
    assert "event: revoked" in body and "event: done" not in body
