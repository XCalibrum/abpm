# SPDX-License-Identifier: LicenseRef-ABPM
"""Role jako encje: własne i zmienione wbudowane, eskalacja, usuwanie."""

from __future__ import annotations

from modules.identity import principal_for
from modules.identity.models import User


async def _user(client, username: str, roles: list[str]) -> dict:
    r = await client.post("/api/users", json={"username": username, "roles": roles})
    assert r.status_code == 201, r.text
    return r.json()


async def _act_as(client, container, user_id: str) -> None:
    async with container.db.sessionmaker() as s:
        user = await s.get(User, user_id)
        assert user is not None
        client._transport.app.state.identity_stub_principal = await principal_for(s, user)


async def _role(client, name: str, permissions: list[str]) -> dict:
    r = await client.post("/api/roles", json={"name": name, "permissions": permissions})
    assert r.status_code == 201, r.text
    return r.json()


async def test_custom_role_gives_its_permissions_and_follows_edits(client, container):
    role = await _role(client, "Magazyn", ["process.run", "record.view"])
    user = await _user(client, "ola", [role["role"]])
    assert user["permissions"] == ["process.run", "record.view"]
    r = await client.patch(f"/api/roles/{role['role']}", json={"permissions": ["usage.view"]})
    assert r.status_code == 200 and r.json()["users"] == 1
    assert (await client.get(f"/api/users/{user['id']}")).json()["permissions"] == ["usage.view"]
    await _act_as(client, container, user["id"])
    assert (await client.get("/api/usage/summary")).status_code == 200
    assert (await client.get("/api/roles")).status_code == 403
    options = (await client.get("/api/role-options")).json()["items"]
    assert {"id": role["role"], "name": "Magazyn", "builtin": False} in options
    found = (await client.get("/api/role-options?q=maga&limit=1")).json()
    assert found["total"] == 1 and found["items"][0]["id"] == role["role"]
    domain = (await client.get("/api/role-options?assignable=domain")).json()["items"]
    assert "administrator" not in [r["id"] for r in domain]


async def test_builtin_role_can_be_changed_and_restored(client):
    user = await _user(client, "jan", ["skill_author"])
    r = await client.patch(
        "/api/roles/skill_author", json={"name": "Trener", "permissions": ["process.run"]}
    )
    assert r.status_code == 200 and r.json()["changed"] and r.json()["name"] == "Trener"
    assert (await client.get(f"/api/users/{user['id']}")).json()["permissions"] == ["process.run"]
    restored = await client.patch("/api/roles/skill_author", json={"reset": True})
    assert restored.json()["name"] == "" and not restored.json()["changed"]
    assert "skill.manage" in restored.json()["permissions"]


async def test_delete_role_removes_it_from_accounts(client):
    role = await _role(client, "Tymczasowa", ["record.view"])
    user = await _user(client, "ewa", ["executor", role["role"]])
    assert (await client.delete(f"/api/roles/{role['role']}")).status_code == 204
    assert (await client.get(f"/api/users/{user['id']}")).json()["roles"] == ["executor"]
    assert (await client.delete("/api/roles/auditor")).status_code == 204
    keys = [r["role"] for r in (await client.get("/api/roles")).json()["items"]]
    assert "auditor" not in keys and role["role"] not in keys
    gone = await client.put(f"/api/users/{user['id']}/roles", json={"roles": ["auditor"]})
    assert gone.status_code == 422


async def test_locked_roles_and_unique_names(client):
    assert (await client.delete("/api/roles/administrator")).status_code == 409
    assert (await client.delete("/api/roles/executor")).status_code == 409
    changed = await client.patch("/api/roles/administrator", json={"permissions": []})
    assert changed.status_code == 409
    await _role(client, "Kadry", [])
    for name in ("kadry", "Wykonawca"):
        r = await client.post("/api/roles", json={"name": name, "permissions": []})
        assert r.status_code == 409, name
    bad = await client.post("/api/roles", json={"name": "Zła", "permissions": ["*"]})
    assert bad.status_code == 422


async def test_nobody_grants_more_than_they_have(client, container):
    strong = await _role(client, "Serwer", ["server.execute"])
    manager = await _user(client, "kadrowa", ["executor"])
    other = await _user(client, "nowy", ["executor"])
    r = await client.patch(
        f"/api/users/{manager['id']}",
        json={"permissions": ["user.manage", "process.run", "record.view"]},
    )
    assert r.status_code == 200, r.text
    await _act_as(client, container, manager["id"])
    ok = await client.post("/api/roles", json={"name": "Podgląd", "permissions": ["record.view"]})
    assert ok.status_code == 201, ok.text
    for response in (
        await client.post("/api/roles", json={"name": "X", "permissions": ["server.execute"]}),
        await client.patch(f"/api/roles/{strong['role']}", json={"permissions": []}),
        await client.delete(f"/api/roles/{strong['role']}"),
        await client.put(f"/api/users/{other['id']}/roles", json={"roles": [strong["role"]]}),
        await client.put(f"/api/users/{other['id']}/roles", json={"roles": ["administrator"]}),
        await client.patch(f"/api/users/{other['id']}", json={"permissions": ["server.files"]}),
        await client.post("/api/users", json={"username": "szef", "roles": ["administrator"]}),
    ):
        assert response.status_code == 403, response.text


async def test_domain_default_role_cannot_be_administrative(client):
    strong = await _role(client, "Ustawienia", ["settings.manage"])
    r = await client.put("/api/auth/provider", json={"default_role": strong["role"]})
    assert r.status_code == 422, r.text
    plain = await _role(client, "Gość", ["process.run"])
    r = await client.put("/api/auth/provider", json={"default_role": plain["role"]})
    assert r.status_code == 200, r.text
    assert (await client.delete(f"/api/roles/{plain['role']}")).status_code == 409
    r = await client.patch(f"/api/roles/{plain['role']}", json={"permissions": ["user.manage"]})
    assert r.status_code == 409


async def test_weaker_manager_cannot_take_over_an_account(client, container):
    boss = await _user(client, "szefowa", ["administrator"])
    manager = await _user(client, "kadrowa", ["executor"])
    held = (await client.get(f"/api/users/{manager['id']}")).json()["permissions"]
    r = await client.patch(
        f"/api/users/{manager['id']}", json={"permissions": [*held, "user.manage"]}
    )
    assert r.status_code == 200, r.text
    plain = await _user(client, "nowy", ["executor"])
    await _act_as(client, container, manager["id"])
    url = f"/api/users/{boss['id']}"
    for response in (
        await client.post(f"{url}/reset-password"),
        await client.post(f"{url}/password", json={"password": "Zmyslone-haslo-123"}),
        await client.post(f"{url}/unlock"),
        await client.patch(url, json={"email": "przejecie@example.com"}),
        await client.patch(url, json={"is_active": False}),
        await client.put(f"{url}/roles", json={"roles": ["executor"]}),
    ):
        assert response.status_code == 403, response.text
    assert (await client.post(f"/api/users/{plain['id']}/reset-password")).status_code == 200
