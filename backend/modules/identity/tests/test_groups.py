# SPDX-License-Identifier: LicenseRef-ABPM
"""Grupy użytkowników: zarządzanie, wybór w oknach i członkostwo w Principal."""

from __future__ import annotations

from modules import identity


async def _user(client, username: str) -> str:
    r = await client.post(
        "/api/users",
        json={"username": username, "display_name": username.title(), "roles": ["executor"]},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def test_group_crud_and_membership(client, container):
    a, b = await _user(client, "anna"), await _user(client, "bartek")
    r = await client.post("/api/groups", json={"name": "Księgowość", "user_ids": [a, b]})
    assert r.status_code == 201, r.text
    group = r.json()
    assert group["member_count"] == 2 and {m["id"] for m in group["members"]} == {a, b}

    dup = await client.post("/api/groups", json={"name": "księgowość"})
    assert dup.status_code == 409

    r = await client.patch(f"/api/groups/{group['id']}", json={"user_ids": [a], "name": "Finanse"})
    assert r.status_code == 200 and r.json()["member_count"] == 1 and r.json()["name"] == "Finanse"

    async with container.db.sessionmaker() as s:
        from sqlalchemy import select

        from modules.identity.models import User

        user = await s.scalar(select(User).where(User.id == a))
        assert (await identity.principal_for(s, user)).group_ids == {group["id"]}
        other = await s.scalar(select(User).where(User.id == b))
        assert (await identity.principal_for(s, other)).group_ids == frozenset()

    listed = await client.get("/api/sharing/groups", params={"q": "fina"})
    assert [g["name"] for g in listed.json()["items"]] == ["Finanse"]
    named = await client.get("/api/sharing/groups", params={"ids": group["id"]})
    assert named.json()["total"] == 1

    assert (await client.delete(f"/api/groups/{group['id']}")).status_code == 204
    assert (await client.get(f"/api/groups/{group['id']}")).status_code == 404


async def test_group_rejects_unknown_member(client):
    r = await client.post("/api/groups", json={"name": "X", "user_ids": ["nie-ma"]})
    assert r.status_code == 422


async def test_user_picker_resolves_ids(client):
    a = await _user(client, "celina")
    picked = await client.get("/api/sharing/users", params={"ids": a, "include_self": "true"})
    assert [u["id"] for u in picked.json()["items"]] == [a]
    assert (await client.get("/api/sharing/users", params={"ids": "nie-ma"})).json()["total"] == 0
