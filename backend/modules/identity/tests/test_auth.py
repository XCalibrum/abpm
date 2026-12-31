# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import pytest
from sqlalchemy import select

from modules import identity
from modules.audit import AuditLog
from modules.identity import security, sessions
from modules.identity.models import AuthSession

ADMIN_PW = "Admin#2026-test"
WORKER_PW = "Atrapa-Testowa#3x9-test"


async def _seed(container, *accounts):
    """Konta w bazie: (login, hasło, role)."""
    async with container.db.sessionmaker() as s:
        for username, password, roles in accounts:
            user = await identity.service.create_user(s, username, username, roles)
            await sessions.set_password(s, user, password)
        await s.commit()


@pytest.fixture
async def auth(client, container):
    await _seed(
        container,
        ("szef", ADMIN_PW, ["administrator"]),
        ("wykonawca", WORKER_PW, ["executor"]),
        ("konfigurator", "Atrapa-Testowa#4x9-test", ["configurator"]),
    )
    container.settings.auth_enabled = True
    return client


async def _login(client, username, password):
    body = {"username": username, "password": password, "bearer": True}
    return await client.post("/api/auth/login", json=body)


async def _bearer(client, username, password):
    token = (await _login(client, username, password)).json()["token"]
    return {"Authorization": f"Bearer {token}"}


async def test_requires_session_and_login_flow(auth):
    assert (await auth.get("/api/auth/status")).json() == {"auth_enabled": True}
    assert (await auth.get("/api/agents")).status_code == 401
    bad = await _login(auth, "szef", "zle-haslo")
    assert bad.status_code == 401 and "login lub hasło" in bad.json()["error"]["message"]
    assert (await _login(auth, "nie-ma", "x")).status_code == 401
    ok = await _login(auth, "szef", ADMIN_PW)
    assert ok.status_code == 200 and "abpm_session" in ok.cookies
    # ciasteczko wystarcza (odnośniki, pobieranie plików)
    me = (await auth.get("/api/me")).json()
    assert me["username"] == "szef" and me["auth_enabled"] is True and "*" in me["permissions"]
    assert (await auth.post("/api/auth/logout")).status_code == 204
    auth.cookies.clear()
    assert (await auth.get("/api/me")).status_code == 401


async def test_token_is_stored_only_as_hmac(auth, container):
    token = (await _login(auth, "szef", ADMIN_PW)).json()["token"]
    async with container.db.sessionmaker() as s:
        rows = list(await s.scalars(select(AuthSession)))
    assert rows and all(token != r.token_digest for r in rows)
    assert rows[0].token_digest == security.token_digest(
        token, container.settings.resolved_secret_key()
    )


async def test_lockout_after_failures_and_unlock(auth, container):
    container.settings.login_max_failures = 3
    for _ in range(3):
        assert (await _login(auth, "wykonawca", "zle")).status_code == 401
    assert (await _login(auth, "wykonawca", WORKER_PW)).status_code == 429
    admin = await _bearer(auth, "szef", ADMIN_PW)
    users = (await auth.get("/api/users", headers=admin)).json()["items"]
    uid = next(u["id"] for u in users if u["username"] == "wykonawca")
    assert (await auth.post(f"/api/users/{uid}/unlock", headers=admin)).status_code == 204
    assert (await _login(auth, "wykonawca", WORKER_PW)).status_code == 200


async def test_permissions_follow_account_and_apply_immediately(auth):
    admin = await _bearer(auth, "szef", ADMIN_PW)
    worker = await _bearer(auth, "wykonawca", WORKER_PW)
    # wykonawca nie konfiguruje ani nie zarządza użytkownikami
    assert (await auth.get("/api/users", headers=worker)).status_code == 403
    assert (await auth.post("/api/credentials", headers=worker, json={})).status_code == 403
    uid = (await auth.get("/api/me", headers=worker)).json()["id"]
    # administrator dokłada uprawnienie, zmiana działa od razu (sesja kończy się, logujemy ponownie)
    upd = await auth.patch(
        f"/api/users/{uid}",
        headers=admin,
        json={"permissions": ["agent.run", "process.run", "task.work", "agent.manage"]},
    )
    assert upd.status_code == 200 and upd.json()["custom_permissions"] is True
    assert (await auth.get("/api/me", headers=worker)).status_code == 401
    worker = await _bearer(auth, "wykonawca", WORKER_PW)
    assert "agent.manage" in (await auth.get("/api/me", headers=worker)).json()["permissions"]
    # szablon roli nadpisuje ręczne uprawnienia
    await auth.patch(f"/api/users/{uid}", headers=admin, json={"roles": ["executor"]})
    worker = await _bearer(auth, "wykonawca", WORKER_PW)
    perms = (await auth.get("/api/me", headers=worker)).json()["permissions"]
    assert "agent.manage" not in perms and "task.work" in perms
    bad = await auth.patch(f"/api/users/{uid}", headers=admin, json={"permissions": ["nie.ma"]})
    assert bad.status_code == 422


async def test_sync_role_locks_to_role_and_copies_it_when_off(auth):
    admin = await _bearer(auth, "szef", ADMIN_PW)
    worker = await _bearer(auth, "wykonawca", WORKER_PW)
    uid = (await auth.get("/api/me", headers=worker)).json()["id"]
    url = f"/api/users/{uid}"
    role = (await auth.get(url, headers=admin)).json()["permissions"]
    off = (await auth.patch(url, headers=admin, json={"sync_role": False})).json()
    assert off["custom_permissions"] is True and off["permissions"] == role
    await auth.patch(url, headers=admin, json={"permissions": ["task.work"]})
    on = (await auth.patch(url, headers=admin, json={"sync_role": True})).json()
    assert on["custom_permissions"] is False and on["permissions"] == role
    # nieaktywne konto nie ma uprawnień, a kopia z roli i tak nie może być pusta
    await auth.patch(url, headers=admin, json={"is_active": False})
    await auth.patch(url, headers=admin, json={"sync_role": False})
    back = (await auth.patch(url, headers=admin, json={"is_active": True})).json()
    assert back["permissions"] == role


async def test_last_admin_and_self_protection(auth):
    admin = await _bearer(auth, "szef", ADMIN_PW)
    me = (await auth.get("/api/me", headers=admin)).json()
    r = await auth.patch(f"/api/users/{me['id']}", headers=admin, json={"is_active": False})
    assert r.status_code in (400, 409)
    r = await auth.patch(f"/api/users/{me['id']}", headers=admin, json={"roles": ["executor"]})
    assert r.status_code in (400, 409)
    r = await auth.post(f"/api/users/{me['id']}/reset-password", headers=admin)
    assert r.status_code == 400


async def test_deactivated_account_and_password_flows(auth):
    admin = await _bearer(auth, "szef", ADMIN_PW)
    worker = await _bearer(auth, "wykonawca", WORKER_PW)
    uid = (await auth.get("/api/me", headers=worker)).json()["id"]
    await auth.patch(f"/api/users/{uid}", headers=admin, json={"is_active": False})
    assert (await auth.get("/api/me", headers=worker)).status_code == 401
    assert (await _login(auth, "wykonawca", WORKER_PW)).status_code == 401
    await auth.patch(f"/api/users/{uid}", headers=admin, json={"is_active": True})
    # reset hasła zwraca hasło tymczasowe raz i działa do logowania
    reset = await auth.post(f"/api/users/{uid}/reset-password", headers=admin)
    temp = reset.json()["temporary_password"]
    worker = await _bearer(auth, "wykonawca", temp)
    weak = await auth.post(
        "/api/auth/password", headers=worker, json={"current_password": temp, "new_password": "abc"}
    )
    assert weak.status_code == 422
    ok = await auth.post(
        "/api/auth/password",
        headers=worker,
        json={"current_password": temp, "new_password": "Nowe#Haslo-2026"},
    )
    assert ok.status_code == 204
    assert (await _login(auth, "wykonawca", "Nowe#Haslo-2026")).status_code == 200


async def test_new_user_gets_temporary_password_and_audit_has_no_secrets(auth, container):
    admin = await _bearer(auth, "szef", ADMIN_PW)
    created = await auth.post(
        "/api/users", headers=admin, json={"username": "nowy", "roles": ["agent_author"]}
    )
    assert created.status_code == 201
    temp = created.json()["temporary_password"]
    assert (await _login(auth, "nowy", temp)).status_code == 200
    async with container.db.sessionmaker() as s:
        rows = list(await s.scalars(select(AuditLog).where(AuditLog.action.like("user.%"))))
    assert rows and not any(temp in str(r.data) for r in rows)
    assert any(r.action == "user.login" for r in rows)


async def test_dev_seed_creates_accounts_from_secret_file_once(client, container, tmp_path):
    from app import seed_dev

    file = tmp_path / "logowanie.md"
    file.write_text(
        "| Login | Hasło | Rola | Co |\n|---|---|---|---|\n"
        "| admin | Atrapa-Testowa#1x9 | administrator | wszystko |\n"
        "| wykonawca | Atrapa-Testowa#3x9 | executor | zadania |\n",
        encoding="utf-8",
    )
    assert await seed_dev.seed(container.db.sessionmaker, file) == ["admin", "wykonawca"]
    container.settings.auth_enabled = True
    assert (await _login(client, "admin", "Atrapa-Testowa#1x9")).status_code == 200
    assert (await _login(client, "wykonawca", "Atrapa-Testowa#3x9")).status_code == 200
    # drugi raz nic nie zmienia (hasło zmienione w aplikacji nie wraca do pliku)
    assert await seed_dev.seed(container.db.sessionmaker, file) == []
    assert await seed_dev.seed(container.db.sessionmaker, tmp_path / "brak.md") == []


GUARDED = [
    ("POST", "/api/agents"),
    ("POST", "/api/skills"),
    ("POST", "/api/knowledge"),
    ("POST", "/api/processes"),
    ("POST", "/api/services"),
    ("POST", "/api/credentials"),
    ("POST", "/api/mcp/servers"),
    ("POST", "/api/mcp/servers/import/preview"),
    ("POST", "/api/mcp/servers/import"),
    ("GET", "/api/mcp/servers/export"),
    ("PUT", "/api/settings/agents.default_model"),
    ("GET", "/api/users"),
    ("GET", "/api/audit"),
]


@pytest.mark.parametrize(("method", "path"), GUARDED)
async def test_executor_is_denied_on_configuration_endpoints(auth, method, path):
    worker = await _bearer(auth, "wykonawca", WORKER_PW)
    r = await auth.request(method, path, headers=worker, json={} if method != "GET" else None)
    assert r.status_code == 403, (method, path, r.status_code)
