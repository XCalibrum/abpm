# SPDX-License-Identifier: LicenseRef-ABPM
"""Hasło nadane przez administratora wymusza zmianę. Formularze wymagają ``form.use``."""

from __future__ import annotations

from modules import identity
from modules.identity import Role, principal_for
from modules.identity.models import User
from modules.identity.service import ROLE_PERMISSIONS
from modules.identity.tests.test_auth import (
    ADMIN_PW,
    WORKER_PW,
    _bearer,
    _login,
    auth,
)

__all__ = ["auth"]

GIVEN = "Atrapa-Nadane#5x7-test"
OWN = "Atrapa-Wlasne#8k2-test"


async def _user_id(client, headers, username: str) -> str:
    users = (await client.get("/api/users", headers=headers)).json()["items"]
    return next(u["id"] for u in users if u["username"] == username)


async def test_password_set_by_admin_must_be_changed_after_login(auth):
    admin = await _bearer(auth, "szef", ADMIN_PW)
    uid = await _user_id(auth, admin, "wykonawca")
    old = await _bearer(auth, "wykonawca", WORKER_PW)
    r = await auth.post(f"/api/users/{uid}/password", json={"password": GIVEN}, headers=admin)
    assert r.status_code == 204
    auth.cookies.clear()
    assert (await auth.get("/api/me", headers=old)).status_code == 401  # sesje zakończone
    assert (await _login(auth, "wykonawca", WORKER_PW)).status_code == 401

    logged = (await _login(auth, "wykonawca", GIVEN)).json()
    assert logged["must_change_password"] is True
    h = {"Authorization": f"Bearer {logged['token']}"}
    blocked = await auth.get("/api/tasks", headers=h)
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "auth.password_change_required"
    assert (await auth.get("/api/me", headers=h)).json()["must_change_password"] is True

    same = {"current_password": GIVEN, "new_password": GIVEN}
    assert (await auth.post("/api/auth/password", json=same, headers=h)).status_code == 422
    change = {"current_password": GIVEN, "new_password": OWN}
    assert (await auth.post("/api/auth/password", json=change, headers=h)).status_code == 204
    assert (await auth.get("/api/tasks", headers=h)).status_code == 200
    assert (await _login(auth, "wykonawca", OWN)).json()["must_change_password"] is False


async def test_set_password_rejects_weak_own_and_non_admin(auth):
    admin = await _bearer(auth, "szef", ADMIN_PW)
    me = (await auth.get("/api/me", headers=admin)).json()["id"]
    uid = await _user_id(auth, admin, "wykonawca")
    weak = await auth.post(f"/api/users/{uid}/password", json={"password": "abc"}, headers=admin)
    assert weak.status_code == 422
    own = await auth.post(f"/api/users/{me}/password", json={"password": GIVEN}, headers=admin)
    assert own.status_code == 400
    worker = await _bearer(auth, "wykonawca", WORKER_PW)
    r = await auth.post(f"/api/users/{me}/password", json={"password": GIVEN}, headers=worker)
    assert r.status_code == 403


async def test_temporary_password_must_be_changed(auth):
    admin = await _bearer(auth, "szef", ADMIN_PW)
    uid = await _user_id(auth, admin, "wykonawca")
    r = await auth.post(f"/api/users/{uid}/reset-password", headers=admin)
    temp = r.json()["temporary_password"]
    assert (await _login(auth, "wykonawca", temp)).json()["must_change_password"] is True


async def test_forms_require_form_use(client, container):
    assert all("form.use" in ROLE_PERMISSIONS[r] for r in (Role.EXECUTOR, Role.AUDITOR))
    async with container.db.sessionmaker() as s:
        user = await identity.service.create_user(s, "bezformularzy", "Bez", ["executor"])
        await identity.service.set_permissions(s, user.id, ["task.work"])
        await s.commit()
        user_id = user.id
    async with container.db.sessionmaker() as s:
        row = await s.get(User, user_id)
        assert row is not None
        client._transport.app.state.identity_stub_principal = await principal_for(s, row)
    assert (await client.get("/api/form-templates")).status_code == 403
    assert (await client.post("/api/form-templates", json={"name": "X"})).status_code == 403
