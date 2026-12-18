# SPDX-License-Identifier: LicenseRef-ABPM
"""Zabezpieczenia przekrojowe: CSRF przy sesji w ciasteczku, nagłówki, logowanie w produkcji, limit prób z IP."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from pydantic import ValidationError

from app import first_admin
from app.core.config import Settings
from modules import identity
from modules.identity import router as identity_router
from modules.identity import security, sessions

PASSWORD = "Atrapa-Testowa#7x9-test"


@pytest.fixture
async def cookie_session(client, container):
    """Zalogowana Ola z sesją tylko w ciasteczku (jak przeglądarka)."""
    async with container.db.sessionmaker() as s:
        user = await identity.service.create_user(s, "ola", "ola", ["executor"])
        await sessions.set_password(s, user, PASSWORD)
        await s.commit()
    container.settings.auth_enabled = True
    r = await client.post("/api/auth/login", json={"username": "ola", "password": PASSWORD})
    assert r.status_code == 200 and client.cookies.get("abpm_session")


async def test_cross_site_write_with_cookie_is_refused(client, cookie_session):
    body = {"current_password": PASSWORD, "new_password": "Inne-Haslo#2024-xyz"}
    for headers in (
        {"Sec-Fetch-Site": "cross-site"},
        {"Sec-Fetch-Site": "same-site"},
        {"Origin": "https://zla-strona.example"},
    ):
        r = await client.post("/api/auth/password", json=body, headers=headers)
        assert r.status_code == 403, headers
        assert r.json()["error"]["code"] == "csrf.rejected"
    # odczyt jest bezpieczny, a żądanie z tej samej strony przechodzi
    assert (
        await client.get("/api/me", headers={"Sec-Fetch-Site": "cross-site"})
    ).status_code == 200
    ok = await client.post(
        "/api/auth/password", json=body, headers={"Sec-Fetch-Site": "same-origin"}
    )
    assert ok.status_code == 204, ok.text


async def test_bearer_and_cookieless_requests_are_not_affected(client, cookie_session):
    token = client.cookies.get("abpm_session")
    client.cookies.clear()
    r = await client.post(
        "/api/auth/logout",
        headers={"Authorization": f"Bearer {token}", "Sec-Fetch-Site": "cross-site"},
    )
    assert r.status_code == 204
    login = await client.post(
        "/api/auth/login",
        json={"username": "ola", "password": PASSWORD},
        headers={"Origin": "https://inna.example"},
    )
    assert login.status_code == 200


async def test_security_headers(client):
    r = await client.get("/api/health")
    for name in (
        "Content-Security-Policy",
        "X-Content-Type-Options",
        "Cross-Origin-Opener-Policy",
        "Permissions-Policy",
    ):
        assert name in r.headers, name
    assert "Strict-Transport-Security" not in r.headers  # tylko w produkcji


def test_prod_always_requires_login(tmp_path):
    common = {"_env_file": None, "data_dir": str(tmp_path)}
    assert Settings(env="prod", **common).auth_enabled is True
    assert Settings(env="dev", **common).auth_enabled is False
    with pytest.raises(ValidationError, match="ABPM_AUTH_ENABLED"):
        Settings(env="prod", auth_enabled=False, **common)


async def test_first_admin_gets_password_in_private_file(container, settings):
    path = await first_admin.ensure(container.db.sessionmaker, settings)
    assert path is not None
    password = (await asyncio.to_thread(Path(path).read_text, encoding="utf-8")).strip()
    async with container.db.sessionmaker() as s:
        user = await sessions.find_by_login(s, "admin")
        assert user is not None and security.verify_password(user.password_hash, password)
        assert user.must_change_password  # losowe hasło jest tymczasowe
    # drugie uruchomienie niczego nie zmienia
    assert await first_admin.ensure(container.db.sessionmaker, settings) is None


async def test_own_admin_password_removes_the_initial_file(client, container, settings):
    path = Path(await first_admin.ensure(container.db.sessionmaker, settings))
    password = (await asyncio.to_thread(path.read_text, encoding="utf-8")).strip()
    container.settings.auth_enabled = True
    r = await client.post("/api/auth/login", json={"username": "admin", "password": password})
    assert r.status_code == 200 and r.json()["must_change_password"] is True
    body = {"current_password": password, "new_password": "Wlasne-Haslo#2026-xyz"}
    changed = await client.post(
        "/api/auth/password", json=body, headers={"Sec-Fetch-Site": "same-origin"}
    )
    assert changed.status_code == 204, changed.text
    assert not await asyncio.to_thread(path.exists)


async def test_many_failed_logins_from_one_address_are_slowed(client, container, monkeypatch):
    monkeypatch.setattr(identity_router, "IP_FAILURES", (3, 600.0))
    container.settings.auth_enabled = True
    for name in ("a1", "a2", "a3"):
        r = await client.post("/api/auth/login", json={"username": name, "password": "zle-haslo-1"})
        assert r.status_code == 401
    r = await client.post("/api/auth/login", json={"username": "a4", "password": "zle-haslo-1"})
    assert r.status_code == 429
