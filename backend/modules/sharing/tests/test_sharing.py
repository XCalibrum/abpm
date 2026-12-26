# SPDX-License-Identifier: LicenseRef-ABPM
"""Udostępnianie: użytkownicy z dostępem, publikacja dopiero po upublicznieniu zależności."""

from __future__ import annotations

import pytest

from modules import identity
from modules.identity import sessions

PASSWORD = "Atrapa-Testowa#7x9-test"


@pytest.fixture
async def users(client, container):
    """Trzy osoby: (nagłówki Oli, nagłówki Jana, id Jana, id Ewy)."""
    ids = {}
    async with container.db.sessionmaker() as s:
        for name in ("ola", "jan", "ewa"):
            user = await identity.service.create_user(
                s, name, name.title(), ["configurator", "skill_author"]
            )
            await sessions.set_password(s, user, PASSWORD)
            ids[name] = user.id
        await s.commit()
    container.settings.auth_enabled = True
    out = []
    for name in ("ola", "jan", "ewa"):
        r = await client.post(
            "/api/auth/login", json={"username": name, "password": PASSWORD, "bearer": True}
        )
        out.append({"Authorization": f"Bearer {r.json()['token']}"})
    client.cookies.clear()
    return out[0], out[1], out[2], ids


async def _chain(client, ola):
    know = (
        await client.post(
            "/api/knowledge",
            headers=ola,
            json={"kind": "text", "title": "Regulamin", "value": "x"},
        )
    ).json()
    skill = (
        await client.post(
            "/api/skills",
            headers=ola,
            json={"name": "Analiza", "instructions": "x", "knowledge": [know["id"]]},
        )
    ).json()
    return know, skill


async def test_shared_user_sees_private_resource_but_cannot_edit(client, users):
    ola, jan, ewa, ids = users
    know, _ = await _chain(client, ola)
    path = f"/api/knowledge/{know['id']}"
    assert (await client.get(path, headers=jan)).status_code == 404

    put = await client.put(
        f"/api/sharing/knowledge/{know['id']}/users", headers=ola, json={"user_ids": [ids["jan"]]}
    )
    assert put.status_code == 200, put.text
    assert [u["id"] for u in put.json()["users"]] == [ids["jan"]]
    granted = put.json()["users"][0]
    assert granted["granted_by"] == "Ola" and granted["granted_at"]
    assert (await client.get(path, headers=jan)).status_code == 200
    listed = await client.get("/api/knowledge", headers=jan)
    assert know["id"] in {i["id"] for i in listed.json()["items"]}
    assert (await client.get(path, headers=ewa)).status_code == 404
    assert (
        await client.put(path, headers=jan, json={"kind": "text", "title": "Z", "value": "y"})
    ).status_code == 403
    assert (
        await client.get(f"/api/sharing/knowledge/{know['id']}", headers=jan)
    ).status_code == 403

    await client.put(
        f"/api/sharing/knowledge/{know['id']}/users", headers=ola, json={"user_ids": []}
    )
    assert (await client.get(path, headers=jan)).status_code == 404


async def test_sharing_with_user_also_shares_private_dependencies(client, users):
    ola, jan, _ewa, ids = users
    know, skill = await _chain(client, ola)
    r = await client.put(
        f"/api/sharing/skill/{skill['id']}/users", headers=ola, json={"user_ids": [ids["jan"]]}
    )
    assert r.status_code == 200, r.text
    assert (await client.get(f"/api/knowledge/{know['id']}", headers=jan)).status_code == 200


async def test_publish_requires_public_dependencies_from_the_leaves_up(client, users):
    ola, jan, _ewa, _ids = users
    know, skill = await _chain(client, ola)

    info = await client.get(f"/api/sharing/skill/{skill['id']}", headers=ola)
    assert [d["id"] for d in info.json()["dependencies"]] == [know["id"]]
    assert info.json()["dependencies"][0]["mine"] is True

    blocked = await client.put(
        f"/api/sharing/skill/{skill['id']}/visibility", headers=ola, json={"visibility": "public"}
    )
    assert blocked.status_code == 422
    assert "Regulamin" in blocked.text

    ok = await client.put(
        f"/api/sharing/knowledge/{know['id']}/visibility",
        headers=ola,
        json={"visibility": "public"},
    )
    assert ok.status_code == 200
    done = await client.put(
        f"/api/sharing/skill/{skill['id']}/visibility", headers=ola, json={"visibility": "public"}
    )
    assert done.status_code == 200 and done.json()["dependencies"] == []
    assert (await client.get(f"/api/skills/{skill['id']}", headers=jan)).status_code == 200


async def test_user_search_is_paged_and_skips_self(client, users):
    ola, _jan, _ewa, _ids = users
    r = await client.get("/api/sharing/users", headers=ola, params={"limit": 1})
    body = r.json()
    assert body["total"] == 2 and len(body["items"]) == 1
    found = await client.get("/api/sharing/users", headers=ola, params={"q": "ewa"})
    assert [u["username"] for u in found.json()["items"]] == ["ewa"]


async def test_unknown_user_and_foreign_resource_rejected(client, users):
    ola, jan, _ewa, _ids = users
    know, _ = await _chain(client, ola)
    bad = await client.put(
        f"/api/sharing/knowledge/{know['id']}/users", headers=ola, json={"user_ids": ["nie-ma"]}
    )
    assert bad.status_code == 422
    foreign = await client.put(
        f"/api/sharing/knowledge/{know['id']}/users", headers=jan, json={"user_ids": []}
    )
    assert foreign.status_code == 404


async def test_deleting_resource_removes_its_shares(client, container, users):
    from sqlalchemy import func, select

    from modules.identity import ResourceShare

    ola, _jan, _ewa, ids = users
    know, skill = await _chain(client, ola)
    await client.put(
        f"/api/sharing/knowledge/{know['id']}/users", headers=ola, json={"user_ids": [ids["jan"]]}
    )
    await client.delete(f"/api/skills/{skill['id']}", headers=ola)
    r = await client.delete(f"/api/knowledge/{know['id']}", headers=ola)
    assert r.status_code in (200, 204), r.text
    async with container.db.sessionmaker() as s:
        left = await s.scalar(
            select(func.count())
            .select_from(ResourceShare)
            .where(ResourceShare.resource_id == know["id"])
        )
    assert left == 0


async def test_group_share_gives_access_to_current_members_with_dependencies(
    client, container, users
):
    ola, jan, ewa, ids = users
    know, skill = await _chain(client, ola)
    async with container.db.sessionmaker() as s:
        group = await identity.groups.create(s, "Zespół", user_ids=[ids["jan"]])
        await s.commit()
        gid = group.id
    path = f"/api/skills/{skill['id']}"
    assert (await client.get(path, headers=jan)).status_code == 404

    put = await client.put(
        f"/api/sharing/skill/{skill['id']}/groups", headers=ola, json={"group_ids": [gid]}
    )
    assert put.status_code == 200, put.text
    assert [g["id"] for g in put.json()["groups"]] == [gid]
    assert (await client.get(path, headers=jan)).status_code == 200
    assert (await client.get(f"/api/knowledge/{know['id']}", headers=jan)).status_code == 200
    assert (await client.get(path, headers=ewa)).status_code == 404

    # członkostwo jest dynamiczne: dołączona osoba dostaje dostęp, a po wyjściu go traci
    async with container.db.sessionmaker() as s:
        await identity.groups.update(s, gid, user_ids=[ids["ewa"]])
        await s.commit()
    assert (await client.get(path, headers=ewa)).status_code == 200
    assert (await client.get(path, headers=jan)).status_code == 404

    bad = await client.put(
        f"/api/sharing/skill/{skill['id']}/groups", headers=ola, json={"group_ids": ["nie-ma"]}
    )
    assert bad.status_code == 422
    await client.put(
        f"/api/sharing/skill/{skill['id']}/groups", headers=ola, json={"group_ids": []}
    )
    assert (await client.get(path, headers=ewa)).status_code == 404


async def test_access_summary_lists_reasons_with_pages(client, container, users):
    ola, _jan, _ewa, ids = users
    know, skill = await _chain(client, ola)
    async with container.db.sessionmaker() as s:
        admin = await identity.service.create_user(s, "szef", "Szef", ["administrator"])
        await sessions.set_password(s, admin, PASSWORD)
        group = await identity.groups.create(s, "Zespół", user_ids=[ids["jan"]])
        await s.commit()
        gid = group.id
    r = await client.post(
        "/api/auth/login", json={"username": "szef", "password": PASSWORD, "bearer": True}
    )
    boss = {"Authorization": f"Bearer {r.json()['token']}"}
    client.cookies.clear()
    await client.put(
        f"/api/sharing/skill/{skill['id']}/groups", headers=ola, json={"group_ids": [gid]}
    )
    base = "/api/sharing/access/knowledge"

    got = await client.get(base, headers=boss, params={"user_id": ids["jan"]})
    assert got.status_code == 200, got.text
    assert got.json()["total"] == 1
    item = got.json()["items"][0]
    assert item["id"] == know["id"] and item["via"] == ["group"] and item["groups"] == ["Zespół"]

    owner = await client.get(base, headers=boss, params={"user_id": ids["ola"]})
    assert owner.json()["items"][0]["via"] == ["owner"]
    none = await client.get(base, headers=boss, params={"user_id": ids["ewa"]})
    assert none.json() == {"items": [], "total": 0}
    miss = await client.get(base, headers=boss, params={"user_id": ids["ola"], "q": "zzz"})
    assert miss.json()["total"] == 0
    assert (await client.get(base, headers=ola, params={"user_id": ids["jan"]})).status_code == 403
    assert (
        await client.get("/api/sharing/access/nic", headers=boss, params={"user_id": ids["jan"]})
    ).status_code == 404


async def test_share_dialog_opens_for_guides_and_unexportable_triggers(client, container, users):
    async with container.db.sessionmaker() as s:
        user = await identity.service.create_user(s, "szef", "Szef", ["administrator"])
        await sessions.set_password(s, user, PASSWORD)
        await s.commit()
    login = await client.post(
        "/api/auth/login", json={"username": "szef", "password": PASSWORD, "bearer": True}
    )
    ola = {"Authorization": f"Bearer {login.json()['token']}"}
    client.cookies.clear()
    guide = await client.post("/api/guides", headers=ola, json={"name": "Start"})
    assert guide.status_code == 201, guide.text
    trigger = await client.post(
        "/api/trigger-services",
        headers=ola,
        json={"name": "Zapytania", "kind": "soap", "event_name": "zapytanie"},
    )
    assert trigger.status_code == 201, trigger.text

    for path in (f"guide/{guide.json()['id']}", f"trigger/{trigger.json()['id']}"):
        info = await client.get(f"/api/sharing/{path}", headers=ola)
        assert info.status_code == 200, info.text
        assert info.json()["dependencies"] == []
        public = await client.put(
            f"/api/sharing/{path}/visibility", headers=ola, json={"visibility": "public"}
        )
        assert public.status_code == 200, public.text
