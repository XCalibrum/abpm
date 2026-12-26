# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

from fastapi import Depends, FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.core.errors import install_error_handlers
from modules.identity import DEFAULT_USERNAME, Permission, Principal, User, resolve_principal
from modules.identity.deps import require


async def test_stub_principal_is_admin_with_all_permissions(db):
    async with db.sessionmaker() as s:
        p = await resolve_principal(s)
        await s.commit()
    assert p.username == DEFAULT_USERNAME and p.is_technical
    assert p.can(Permission.AUDIT_READ) and p.can("cokolwiek.dalej")


async def test_default_user_is_created_once(db):
    async with db.sessionmaker() as s:
        first = await resolve_principal(s)
        second = await resolve_principal(s)
        await s.commit()
        count = await s.scalar(select(func.count()).select_from(User))
    assert first.user_id == second.user_id and count == 1


def test_principal_without_permission_is_refused():
    p = Principal(user_id="u", username="u", display_name="U", permissions=frozenset())
    assert not p.can(Permission.AUDIT_READ)


async def test_me_returns_current_user_and_auth_disabled(client):
    r = await client.get("/api/me")
    assert r.status_code == 200
    body = r.json()
    assert body["username"] == "admin" and body["auth_enabled"] is False
    assert body["permissions"] == ["*"]


async def test_require_dependency_refuses_with_human_message():
    """Gotowość na logowanie: ``require`` odmawia (403), gdy resolwer zwróci użytkownika bez uprawnień."""
    app = FastAPI()
    install_error_handlers(app)
    limited = Principal(user_id="u", username="u", display_name="U", permissions=frozenset())

    async def fake_user() -> Principal:
        return limited

    from modules.identity import deps

    app.dependency_overrides[deps.current_user] = fake_user

    @app.get("/x")
    async def x(_: Principal = Depends(require(Permission.AUDIT_READ))) -> dict[str, bool]:
        return {"ok": True}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as ac:
        r = await ac.get("/x")
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "forbidden"


async def test_users_are_paged_and_searched_on_the_server(client):
    people = (("lukasz", "Łukasz Testowy", "lt@example.com"), ("zofia", "Zofia Testowa", ""))
    for login, name, mail in people:
        body = {"username": login, "display_name": name, "email": mail}
        r = await client.post("/api/users", json={**body, "roles": ["executor"]})
        assert r.status_code == 201, r.text
    page = (await client.get("/api/users?limit=1&offset=1")).json()
    assert page["total"] == 3 and len(page["items"]) == 1
    assert ["L", 1] in page["letters"]
    found = (await client.get("/api/users?letter=L")).json()
    assert [u["display_name"] for u in found["items"]] == ["Łukasz Testowy"]
    by_mail = (await client.get("/api/users?q=lt@example")).json()
    assert by_mail["total"] == 1
