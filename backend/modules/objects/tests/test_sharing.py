# SPDX-License-Identifier: LicenseRef-ABPM
"""Udostępnianie obiektów: prywatny, publiczny, wskazani użytkownicy oraz dostępy pośrednie (agent, proces, strona)."""

from __future__ import annotations

import pytest

from modules import identity, objects
from modules.mcp_gateway.grants import Grant
from modules.objects.vectors import VectorIndex
from modules.sharing.tests.test_sharing import users  # noqa: F401

FIELDS = [{"label": "Nazwa", "type": "text", "required": True}]


@pytest.fixture
async def authors(container, users):  # noqa: F811
    """Ola i Jan tworzą obiekty i pracują na rekordach (rola autora procesów)."""
    async with container.db.sessionmaker() as s:
        for name in ("ola", "jan"):
            for role in ("process_author", "agent_author"):
                s.add(identity.UserRole(user_id=users[3][name], role=role))
        await s.commit()


@pytest.fixture
async def secret(client, users, authors):  # noqa: F811
    """Prywatny obiekt Oli z jednym rekordem: (id obiektu, id rekordu)."""
    ola = users[0]
    obj = await client.post("/api/objects", headers=ola, json={"name": "Klienci", "fields": FIELDS})
    assert obj.status_code == 201, obj.text
    assert obj.json()["visibility"] == "private" and obj.json()["editable"] is True
    oid = obj.json()["id"]
    r = await client.post(f"/api/objects/{oid}/publish", headers=ola, json={})
    assert r.status_code == 200, r.text
    rec = await client.post(
        f"/api/objects/{oid}/records", headers=ola, json={"data": {"nazwa": "Alfa"}}
    )
    assert rec.status_code == 201, rec.text
    return oid, rec.json()["id"]


async def test_private_object_looks_missing_to_others(client, users, secret):  # noqa: F811
    _, jan, _, _ = users
    oid, rid = secret
    listed = (await client.get("/api/objects", headers=jan)).json()
    assert listed["total"] == 0 and listed["items"] == []
    for path in (
        f"/api/objects/{oid}",
        f"/api/objects/{oid}/records",
        f"/api/objects/{oid}/records/{rid}",
        f"/api/objects/{oid}/records.csv",
        f"/api/objects/{oid}/export",
        f"/api/objects/{oid}/versions",
        f"/api/objects/{oid}/views",
        f"/api/objects/{oid}/related-lists",
        f"/api/objects/{oid}/quick-actions",
        f"/api/sharing/object/{oid}",
    ):
        assert (await client.get(path, headers=jan)).status_code == 404, path
    new = {"data": {"nazwa": "Beta"}}
    assert (
        await client.post(f"/api/objects/{oid}/records", headers=jan, json=new)
    ).status_code == 404
    r = await client.delete(f"/api/objects/{oid}/records/{rid}", headers=jan)
    assert r.status_code == 404
    assert (await client.delete(f"/api/objects/{oid}", headers=jan)).status_code == 404


async def test_shared_user_works_with_records_but_cannot_change_definition(
    client,
    users,  # noqa: F811
    secret,
):
    ola, jan, _, ids = users
    oid, _ = secret
    r = await client.put(
        f"/api/sharing/object/{oid}/users", headers=ola, json={"user_ids": [ids["jan"]]}
    )
    assert r.status_code == 200, r.text
    found = await client.get(f"/api/objects/{oid}", headers=jan)
    assert found.status_code == 200 and found.json()["editable"] is False
    new = {"data": {"nazwa": "Beta"}}
    assert (
        await client.post(f"/api/objects/{oid}/records", headers=jan, json=new)
    ).status_code == 201
    spec = {"name": "Przejęte", "fields": FIELDS}
    assert (await client.put(f"/api/objects/{oid}", headers=jan, json=spec)).status_code == 403
    assert (await client.delete(f"/api/objects/{oid}", headers=jan)).status_code == 403
    r = await client.put(f"/api/objects/{oid}/api", headers=jan, json={"enabled": True})
    assert r.status_code == 403
    r = await client.put(
        f"/api/sharing/object/{oid}/visibility", headers=jan, json={"visibility": "public"}
    )
    assert r.status_code == 403


async def test_reference_titles_of_hidden_object_are_not_shown(client, users, secret):  # noqa: F811
    ola, jan, _, _ = users
    oid, rid = secret
    fields = [*FIELDS, {"label": "Klient", "type": "reference", "ref_object": oid}]
    order = await client.post(
        "/api/objects", headers=ola, json={"name": "Zamówienia", "fields": fields}
    )
    order_id = order.json()["id"]
    await client.post(f"/api/objects/{order_id}/publish", headers=ola, json={})
    await client.post(
        f"/api/objects/{order_id}/records",
        headers=ola,
        json={"data": {"nazwa": "Z1", "klient": rid}},
    )
    r = await client.put(
        f"/api/sharing/object/{order_id}/visibility", headers=ola, json={"visibility": "public"}
    )
    assert r.status_code == 200, r.text  # relacja nie wymaga upublicznienia drugiego obiektu
    mine = (await client.get(f"/api/objects/{order_id}/records", headers=ola)).json()
    assert mine["refs"]["klient"][rid] == "Alfa"
    seen = (await client.get(f"/api/objects/{order_id}/records", headers=jan)).json()
    assert seen["refs"]["klient"][rid] == rid
    # cudzego prywatnego obiektu nie da się też wskazać we własnym
    r = await client.post("/api/objects", headers=jan, json={"name": "Moje", "fields": fields})
    assert r.status_code == 422, r.text


async def test_agent_reads_only_what_its_human_sees(client, container, users, secret):  # noqa: F811
    ola, _, _, ids = users
    oid, rid = secret
    skill = await client.post(
        "/api/skills",
        headers=ola,
        json={"name": "Dane", "abpm_data": {"enabled": True, "objects": [oid]}},
    )
    assert skill.status_code == 201, skill.text
    agent = await client.post("/api/agents", headers=ola, json={"name": "Doradca", "role": "D"})
    agent_id = agent.json()["id"]
    spec = {**agent.json()["spec"], "skills": [skill.json()["id"]]}
    r = await client.put(f"/api/agents/{agent_id}", headers=ola, json=spec)
    assert r.status_code == 200, r.text
    tools = objects.abpm_data.builtins(
        container.db.sessionmaker, VectorIndex(container.db.sessionmaker, None)
    )

    async def get(user_id: str | None):
        grant = Grant(
            id="g",
            run_id=None,
            agent_id=agent_id,
            user_id=user_id,
            tools=frozenset(),
            builtins=frozenset(),
        )
        return await tools["objects_get"].handler(grant, {"record_id": rid})

    owner = (await client.get("/api/me", headers=ola)).json()["id"]
    assert (await get(owner))["record_id"] == rid
    assert isinstance(await get(ids["jan"]), str)
    assert isinstance(await get(None), str)


async def test_process_and_page_follow_the_owner(client, users, secret):  # noqa: F811
    ola, jan, _, _ = users
    oid, rid = secret
    step = {
        "id": "odczyt",
        "kind": "object_read",
        "title": "Odczyt",
        "pool": "p",
        "object_id": oid,
    }
    agent = await client.post("/api/agents", headers=jan, json={"name": "Pomocnik", "role": "P"})
    assert agent.status_code == 201, agent.text
    pool = {"id": "p", "name": "P", "agent_id": agent.json()["id"]}
    spec = {"name": "Podgląd", "pools": [pool], "steps": [step]}
    made = await client.post("/api/processes", headers=jan, json={"name": "Podgląd"})
    assert made.status_code == 201, made.text
    r = await client.put(f"/api/processes/{made.json()['id']}", headers=jan, json=spec)
    assert r.status_code == 422 and "access.private" in r.text, r.text
    page = {"name": "Lista", "components": [{"id": "t", "type": "table", "object_id": oid}]}
    r = await client.post("/api/pages", headers=jan, json=page)
    assert r.status_code == 422 and "access.private" in r.text, r.text

    created = await client.post("/api/pages", headers=ola, json=page)
    assert created.status_code == 201, created.text
    pid = created.json()["id"]
    assert (await client.post(f"/api/pages/{pid}/publish", headers=ola, json={})).status_code == 200
    path = f"/api/pages/{pid}/components/t/data"
    # Jan widzi stronę dzięki object.manage, ale nie jest jej odbiorcą, więc danych nie dostaje
    r = await client.get(path, headers=jan)
    assert r.status_code == 403 and "Alfa" not in r.text
    # odbiorca strony czyta jej dane prawami autora, bez udostępnienia obiektu
    me = (await client.get("/api/me", headers=jan)).json()["id"]
    r = await client.put(f"/api/pages/{pid}/shares", headers=ola, json={"users": [me], "roles": []})
    assert r.status_code == 200, r.text
    r = await client.get(path, headers=jan)
    assert r.status_code == 200 and "Alfa" in r.text, r.text
    assert (await client.get(f"/api/objects/{oid}/records/{rid}", headers=jan)).status_code == 404
