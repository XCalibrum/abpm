# SPDX-License-Identifier: LicenseRef-ABPM
"""Usługi, poświadczenia, serwery MCP, wiedza i wyzwalacze: prywatne właściciela, publiczne dla wszystkich."""

from __future__ import annotations

import pytest

from modules import identity
from modules.identity import sessions

PASSWORD = "Atrapa-Testowa#7x9-test"


@pytest.fixture
async def users(client, container):
    """Dwie osoby z tymi samymi uprawnieniami (bez administratora): (nagłówki Oli, nagłówki Jana)."""
    async with container.db.sessionmaker() as s:
        for name in ("ola", "jan"):
            roles = ["configurator", "skill_author"]
            user = await identity.service.create_user(s, name, name, roles)
            await sessions.set_password(s, user, PASSWORD)
        await s.commit()
    container.settings.auth_enabled = True
    out = []
    for name in ("ola", "jan"):
        r = await client.post(
            "/api/auth/login", json={"username": name, "password": PASSWORD, "bearer": True}
        )
        out.append({"Authorization": f"Bearer {r.json()['token']}"})
    client.cookies.clear()
    return out


CREATE = {
    "/api/credentials": {"name": "Klucz Oli", "kind": "bearer", "secret": {"token": "abc"}},
    "/api/services": {"name": "CRM Oli", "base_url": "https://crm.example"},
    "/api/mcp/servers": {
        "name": "Serwer Oli",
        "transport": "http",
        "url": "https://mcp.example.com/mcp",
    },
    "/api/trigger-services": {"name": "Hak Oli", "kind": "webhook", "event_name": "faktura"},
}


async def _ids(client, path, headers, **params):
    r = await client.get(path, headers=headers, params=params)
    assert r.status_code == 200, r.text
    return {item["id"] for item in r.json()["items"]}


@pytest.mark.parametrize("path", list(CREATE))
async def test_private_until_published_and_editable_only_by_owner(client, users, path):
    ola, jan = users
    created = await client.post(path, headers=ola, json=CREATE[path])
    assert created.status_code == 201, created.text
    item = created.json()["id"]
    meta = f"{path}/{item}/meta"

    assert item in await _ids(client, path, ola)
    assert item not in await _ids(client, path, jan)
    assert (await client.delete(f"{path}/{item}", headers=jan)).status_code == 404
    stolen = await client.patch(meta, headers=jan, json={"visibility": "public"})
    assert stolen.status_code == 404

    published = await client.patch(meta, headers=ola, json={"visibility": "public"})
    assert published.status_code == 200 and published.json()["visibility"] == "public"
    assert item in await _ids(client, path, jan)
    assert item in await _ids(client, path, jan, scope="public")
    assert item not in await _ids(client, path, jan, scope="mine")
    assert (await client.delete(f"{path}/{item}", headers=jan)).status_code == 403
    hidden = await client.patch(meta, headers=jan, json={"visibility": "private"})
    assert hidden.status_code == 403


async def test_webhook_address_and_events_stay_with_owner(client, users):
    ola, jan = users
    path = "/api/trigger-services"
    item = (await client.post(path, headers=ola, json=CREATE[path])).json()["id"]
    await client.patch(f"{path}/{item}/meta", headers=ola, json={"visibility": "public"})
    assert (await client.get(f"{path}/{item}", headers=jan)).status_code == 200
    for tail in ("token", "events", "clients"):
        assert (await client.get(f"{path}/{item}/{tail}", headers=jan)).status_code == 403, tail
        assert (await client.get(f"{path}/{item}/{tail}", headers=ola)).status_code == 200, tail


async def test_cannot_point_at_someone_elses_private_credential(client, users):
    ola, jan = users
    cred = (
        await client.post("/api/credentials", headers=ola, json=CREATE["/api/credentials"])
    ).json()
    body = {"name": "CRM Jana", "base_url": "https://crm.example", "credential_id": cred["id"]}
    refused = await client.post("/api/services", headers=jan, json=body)
    assert refused.status_code == 422 and "prywatny" in refused.text
    await client.patch(
        f"/api/credentials/{cred['id']}/meta", headers=ola, json={"visibility": "public"}
    )
    # widoczne cudze poświadczenie nadal nie trafi pod adres wybrany przez Jana (audyt pkt 22)
    public = await client.post("/api/services", headers=jan, json=body)
    assert public.status_code == 422 and "access.credential_owner" in public.text
    assert (await client.post("/api/services", headers=ola, json=body)).status_code == 201
    # nazwy miejsc użycia widzi tylko właściciel
    seen = (await client.get(f"/api/credentials/{cred['id']}", headers=jan)).json()
    assert seen["used_by"] == []
    mine = (await client.get(f"/api/credentials/{cred['id']}", headers=ola)).json()
    assert mine["used_by"]


async def test_private_service_tools_are_hidden_from_others(client, users):
    ola, jan = users
    body = CREATE["/api/services"]
    item = (await client.post("/api/services", headers=ola, json=body)).json()["id"]
    assert item in await _ids(client, "/api/mcp/tools/services", ola)
    assert item not in await _ids(client, "/api/mcp/tools/services", jan)
    skill = {
        "name": "Skill Jana",
        "instructions": "Pomagaj.",
        "tools": [{"service_id": item, "operation": "brak"}],
    }
    refused = await client.post("/api/skills", headers=jan, json=skill)
    assert refused.status_code == 422, refused.text


async def test_private_knowledge_can_be_published(client, users):
    ola, jan = users
    body = {"kind": "text", "title": "Zasady Oli", "value": "Zmyślona treść."}
    item = (await client.post("/api/knowledge", headers=ola, json=body)).json()["id"]
    assert item not in await _ids(client, "/api/knowledge", jan)
    published = await client.patch(
        f"/api/knowledge/{item}/meta", headers=ola, json={"visibility": "public"}
    )
    assert published.status_code == 200, published.text
    assert item in await _ids(client, "/api/knowledge", jan)


async def test_private_skill_cannot_be_attached_to_someone_elses_agent(client, users, container):
    ola, jan = users
    async with container.db.sessionmaker() as s:
        jan_id = (await client.get("/api/me", headers=jan)).json()["id"]
        await identity.service.set_permissions(s, jan_id, ["agent.manage", "skill.manage"])
        await s.commit()
    # zmiana uprawnień kończy sesje
    r = await client.post(
        "/api/auth/login", json={"username": "jan", "password": PASSWORD, "bearer": True}
    )
    jan = {"Authorization": f"Bearer {r.json()['token']}"}
    client.cookies.clear()
    body = {"name": "Skill Oli", "instructions": "Pomagaj."}
    skill = (await client.post("/api/skills", headers=ola, json=body)).json()["id"]
    agent = {"name": "Agent Jana", "skills": [skill]}
    refused = await client.post("/api/agents", headers=jan, json=agent)
    assert refused.status_code == 422 and "prywatny" in refused.text, refused.text
    await client.patch(f"/api/skills/{skill}/meta", headers=ola, json={"visibility": "public"})
    assert (await client.post("/api/agents", headers=jan, json=agent)).status_code == 201
