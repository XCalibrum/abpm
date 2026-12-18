# SPDX-License-Identifier: LicenseRef-ABPM
"""Audyt bezpieczeństwa, etap 7: atak z zewnątrz. Tryb bez logowania odrzuca żądania obcych stron i obcy nagłówek
``Host``, blokada logowania działa na parę login i adres (bez blokowania cudzego konta i bez wyliczania kont), tokeny
w ścieżce nie trafiają do dziennika dostępu, formularz publiczny ma limit na cały formularz."""

from __future__ import annotations

import logging

import httpx
from pydantic import SecretStr
from starlette.responses import PlainTextResponse

from app.core.access_log import RedactTokens
from app.core.csrf import CsrfGuardMiddleware
from app.core.ratelimit import RateLimiter
from modules.identity import router as identity_router
from modules.identity import service as identity_service
from modules.identity import sessions
from modules.triggers import router as triggers_router
from modules.triggers.tests.test_form_trigger import _form, _token
from modules.triggers.tests.test_triggers import INPUTS, _setup

PASSWORD = "Atrapa-Testowa#7x9-test"


async def test_open_mode_refuses_other_sites_but_not_public_token_routes(client):
    body = {"name": "Agent", "role": "Analityk"}
    for headers in ({"Sec-Fetch-Site": "cross-site"}, {"Origin": "https://zla-strona.example"}):
        r = await client.post("/api/agents", json=body, headers=headers)
        assert r.status_code == 403 and r.json()["error"]["code"] == "csrf.rejected", headers
    ok = await client.post("/api/agents", json=body, headers={"Sec-Fetch-Site": "same-origin"})
    assert ok.status_code == 201, ok.text
    hook = await client.post(
        "/api/hooks/brak-tokenu", json={}, headers={"Sec-Fetch-Site": "cross-site"}
    )
    assert hook.status_code != 403


async def _ok(scope, receive, send):
    await PlainTextResponse("ok")(scope, receive, send)


async def test_open_mode_answers_only_local_hosts():
    app = CsrfGuardMiddleware(
        _ok, cookie="abpm_session", open_mode=lambda _s: True, allowed_hosts=["xbpm.firma.lan:8100"]
    )
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://x") as c:
        for host, status in (
            ("localhost:5180", 200),
            ("127.0.0.1:8100", 200),
            ("[::1]:8100", 200),
            ("xbpm.firma.lan:8100", 200),
            ("zla-strona.example", 421),
            ("localhost.zla-strona.example:8100", 421),
        ):
            assert (await c.get("/api/me", headers={"Host": host})).status_code == status, host


async def test_login_lock_is_per_address_and_does_not_reveal_accounts(
    client, container, monkeypatch
):
    async with container.db.sessionmaker() as s:
        user = await identity_service.create_user(s, "ola", "ola", ["executor"])
        await sessions.set_password(s, user, PASSWORD)
        await s.commit()
    container.settings.auth_enabled = True
    container.settings.login_max_failures = 3
    monkeypatch.setattr(identity_router, "client_ip", lambda r: r.headers.get("X-Test-Ip"))

    async def login(name: str, password: str, ip: str) -> int:
        r = await client.post(
            "/api/auth/login",
            json={"username": name, "password": password},
            headers={"X-Test-Ip": ip},
        )
        return r.status_code

    for name in ("ola", "nikt"):  # istniejące i nieistniejące konto zachowują się tak samo
        assert [await login(name, "zle-haslo-1", "10.0.0.66") for _ in range(4)] == [401] * 3 + [
            429
        ]
    assert await login("ola", PASSWORD, "10.0.0.66") == 429
    assert await login("ola", PASSWORD, "10.0.0.7") == 200  # właściciel z innego adresu wchodzi


def test_access_log_hides_tokens_in_path():
    record = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        "",
        0,
        '%s - "%s %s HTTP/%s" %d',
        ("1.2.3.4:5", "POST", "/api/hooks/tajny-token?api_key=klucz", "1.1", 202),
        None,
    )
    RedactTokens().filter(record)
    line = record.getMessage()
    assert "tajny-token" not in line and "klucz" not in line
    assert "/api/hooks/***?api_key=***" in line


async def test_public_form_has_a_limit_for_the_whole_form(client, container, monkeypatch):
    monkeypatch.setattr(triggers_router, "_form_service_limits", (RateLimiter(limit=2),))
    pid = await _setup(client, container, {"kind": "manual"}, INPUTS)
    token = _token(await _form(client, pid))
    codes = [
        (
            await client.post(
                f"/api/public-forms/{token}", json={"values": {"osoba": f"Osoba {n}"}}
            )
        ).status_code
        for n in range(3)
    ]
    assert codes == [202, 202, 429]


async def test_login_returns_token_only_to_api_clients(client, container):
    async with container.db.sessionmaker() as s:
        user = await identity_service.create_user(s, "ola", "ola", ["executor"])
        await sessions.set_password(s, user, PASSWORD)
        await s.commit()
    container.settings.auth_enabled = True
    body = {"username": "ola", "password": PASSWORD}
    browser = await client.post("/api/auth/login", json=body)
    assert browser.status_code == 200 and "token" not in browser.json()
    api = await client.post("/api/auth/login", json={**body, "bearer": True})
    assert api.json()["token"]


async def test_health_details_only_for_signed_in_local_or_supervisor(client, container):
    container.settings.auth_enabled = True
    app = client._transport.app
    remote = httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, client=("10.1.2.3", 5000)), base_url="http://test"
    )
    async with remote:
        anonymous = (await remote.get("/api/health")).json()
        assert anonymous == {"status": "ok"}
        assert (await remote.get("/api/about")).status_code == 401
        container.settings.node_token = SecretStr("token-nadzorcy-1234")
        node = await remote.get("/api/health", headers={"X-Node-Token": "token-nadzorcy-1234"})
        assert "active_runs" in node.json()
    assert "version" in (await client.get("/api/health")).json()  # ten sam komputer


async def test_session_expires_after_idle_time_and_moves_with_use(client, container):
    from datetime import timedelta

    from sqlalchemy import select

    from app.core.db import utcnow
    from modules.identity.models import AuthSession

    async with container.db.sessionmaker() as s:
        user = await identity_service.create_user(s, "ola", "ola", ["executor"])
        await sessions.set_password(s, user, PASSWORD)
        await s.commit()
    container.settings.auth_enabled = True
    container.settings.session_idle_minutes = 30
    body = {"username": "ola", "password": PASSWORD, "bearer": True}
    token = (await client.post("/api/auth/login", json=body)).json()["token"]
    client.cookies.clear()
    headers = {"Authorization": f"Bearer {token}"}

    async def set_expiry(delta: timedelta) -> None:
        async with container.db.sessionmaker() as s:
            row = await s.scalar(select(AuthSession))
            row.expires_at = utcnow() + delta
            await s.commit()

    await set_expiry(timedelta(minutes=5))  # użycie przesuwa koniec o kolejne 30 minut
    assert (await client.get("/api/me", headers=headers)).status_code == 200
    async with container.db.sessionmaker() as s:
        row = await s.scalar(select(AuthSession))
        assert row.expires_at > utcnow() + timedelta(minutes=25)
    await set_expiry(timedelta(seconds=-1))  # bezczynność przekroczona
    assert (await client.get("/api/me", headers=headers)).status_code == 401
