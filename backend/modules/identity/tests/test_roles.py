# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import pytest

from modules.identity import Permission, Role, permissions_for, principal_for
from modules.identity.models import User
from modules.identity.service import ROLE_PERMISSIONS


async def _user(client, username: str, roles: list[str]) -> dict:
    r = await client.post("/api/users", json={"username": username, "roles": roles})
    assert r.status_code == 201, r.text
    return r.json()


async def _act_as(client, container, user_id: str) -> None:
    """Stub nie ma logowania — test podstawia użytkownika wprost w stanie aplikacji."""
    async with container.db.sessionmaker() as s:
        user = await s.get(User, user_id)
        assert user is not None
        client._transport.app.state.identity_stub_principal = await principal_for(s, user)


def test_role_permission_matrix():
    executor = ROLE_PERMISSIONS[Role.EXECUTOR]
    assert {"process.run", "task.work", "agent.run"} <= executor
    assert not executor & {"process.manage", "agent.manage", "skill.manage", "user.manage"}
    assert "skill.manage" in ROLE_PERMISSIONS[Role.SKILL_AUTHOR]
    assert "agent.manage" not in ROLE_PERMISSIONS[Role.SKILL_AUTHOR]
    author = ROLE_PERMISSIONS[Role.PROCESS_AUTHOR]
    assert {
        "process.manage",
        "agent.manage",
        "process.run",
    } <= author and "skill.manage" not in author
    assert ROLE_PERMISSIONS[Role.ADMINISTRATOR] == {"*"}
    # wiele ról = suma uprawnień; nieznana rola jest ignorowana
    both = permissions_for({"skill_author", "process_author", "kto_to"})
    assert {"skill.manage", "process.manage"} <= both


def test_manage_includes_view_but_not_the_other_way():
    from modules.identity.service import Principal

    editor = Principal("u1", "e", "E", permissions=frozenset({"trigger.manage", "object.manage"}))
    assert editor.can("trigger.view") and editor.can("object.view") and editor.can("trigger.manage")
    # rekordy to osobne uprawnienie: definicje obiektów ich nie dają
    assert not editor.can("record.view") and not editor.can("record.manage")
    viewer = Principal(
        "u2", "v", "V", permissions=frozenset({"trigger.view", "record.view", "usage.view"})
    )
    assert viewer.can("trigger.view") and viewer.can("record.view") and viewer.can("usage.view")
    assert not viewer.can("trigger.manage") and not viewer.can("record.manage")
    assert not viewer.can("settings.manage")


async def test_view_only_user_reads_but_cannot_change(client, container):
    user = await _user(client, "podglad", ["executor"])
    r = await client.patch(
        f"/api/users/{user['id']}",
        json={"permissions": ["trigger.view", "record.view", "usage.view"]},
    )
    assert r.status_code == 200, r.text
    await _act_as(client, container, user["id"])
    assert (await client.get("/api/trigger-services")).status_code == 200
    assert (await client.post("/api/trigger-services", json={})).status_code == 403
    assert (await client.get("/api/usage/summary")).status_code == 200
    assert (await client.get("/api/services")).status_code == 403
    assert (await client.get("/api/objects")).status_code == 200  # rekordy wymagają listy obiektów
    assert (await client.post("/api/objects/x/records", json={"data": {}})).status_code == 403


async def test_stub_admin_keeps_all_permissions_via_administrator_role(client):
    me = (await client.get("/api/me")).json()
    assert me["roles"] == ["administrator"] and me["permissions"] == ["*"]
    perms = (await client.get("/api/me/permissions")).json()
    assert perms == {"roles": ["administrator"], "permissions": ["*"]}


async def test_admin_manages_users_and_roles_but_keeps_last_admin(client):
    me = (await client.get("/api/me")).json()
    anna = await _user(client, "anna", ["executor", "skill_author"])
    assert anna["roles"] == ["executor", "skill_author"]
    changed = await client.put(f"/api/users/{anna['id']}/roles", json={"roles": ["process_author"]})
    assert changed.json()["roles"] == ["process_author"]
    assert (
        await client.put(f"/api/users/{anna['id']}/roles", json={"roles": ["nieznana"]})
    ).status_code == 422
    # ostatniemu administratorowi nie wolno zabrać roli
    r = await client.put(f"/api/users/{me['id']}/roles", json={"roles": ["executor"]})
    assert r.status_code == 409 and r.json()["error"]["code"] == "identity.last_admin"
    assert (await client.post("/api/users", json={"username": "ANNA"})).status_code == 409
    listed = (await client.get("/api/users")).json()["items"]
    assert {u["username"] for u in listed} >= {"admin", "anna"}


@pytest.mark.parametrize(
    ("role", "can_run", "can_agent", "can_process", "can_skill", "can_users"),
    [
        ("executor", True, False, False, False, False),
        ("skill_author", True, False, False, True, False),
        ("process_author", True, True, True, False, False),
    ],
)
async def test_server_enforces_roles(
    client, container, role, can_run, can_agent, can_process, can_skill, can_users
):
    user = await _user(client, f"u_{role}", [role])
    await _act_as(client, container, user["id"])
    agent = await client.post("/api/agents", json={"name": f"A {role}", "role": "Analityk"})
    process = await client.post("/api/processes", json={"name": f"P {role}"})
    skill = await client.post("/api/skills", json={"name": f"S {role}", "instructions": "b"})
    users = await client.get("/api/users")

    def allowed(r) -> bool:  # type: ignore[no-untyped-def]
        assert r.status_code in (200, 201, 403), r.text  # 403 = odmowa serwera, nie błąd danych
        return r.status_code != 403

    assert allowed(agent) is can_agent
    assert allowed(process) is can_process
    assert allowed(skill) is can_skill
    assert allowed(users) is can_users
    # każdy zalogowany może czytać własne uprawnienia
    assert (await client.get("/api/me/permissions")).json()["roles"] == [role]
    assert can_run == (
        "process.run" in (await client.get("/api/me/permissions")).json()["permissions"]
    )


async def test_administrator_role_can_do_everything(client, container):
    admin = await _user(client, "szefowa", ["administrator"])
    await _act_as(client, container, admin["id"])
    assert (await client.get("/api/users")).status_code == 200
    assert (
        await client.post("/api/agents", json={"name": "Zespół", "role": "Analityk"})
    ).status_code == 201


def test_permission_enum_has_new_entries():
    assert (
        Permission.SKILL_MANAGE.value == "skill.manage"
        and Permission.USER_MANAGE.value == "user.manage"
    )
