# SPDX-License-Identifier: LicenseRef-ABPM
"""Strony list procesów, agentów i usług wyzwalających: uprawnienia przed stroną, ``ids``, ``exclude`` i foldery."""

from __future__ import annotations

from modules.identity import principal_for, resolve_principal
from modules.identity.models import User


async def _user(client, name: str, role: str = "process_author") -> str:
    r = await client.post("/api/users", json={"username": name, "roles": [role]})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _as(client, container, user_id: str | None) -> None:
    async with container.db.sessionmaker() as s:
        if user_id is None:
            principal = await resolve_principal(s)
        else:
            principal = await principal_for(s, await s.get(User, user_id))
    client._transport.app.state.identity_stub_principal = principal


async def _create(client, kind: str, name: str) -> str:
    r = await client.post(f"/api/{kind}", json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _get(client, resource: str, **params) -> dict:
    r = await client.get(f"/api/{resource}", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def _names(body: dict) -> list[str]:
    return [x["name"] for x in body["items"]]


async def test_page_counts_only_visible_items_and_filters_by_ids(client, container):
    ann = await _user(client, "ania")
    bob = await _user(client, "bartek")
    for kind in ("processes", "agents"):
        await _as(client, container, ann)
        await _create(client, kind, "A cudzy prywatny")
        await _as(client, container, bob)
        first = await _create(client, kind, "B mój")
        second = await _create(client, kind, "C mój")

        page = await _get(client, kind, limit=1)
        # cudzy prywatny nie zajmuje miejsca na stronie i nie liczy się do sumy
        assert _names(page) == ["B mój"] and page["total"] == 2 and page["all_total"] == 2
        assert page["letters"] == [["B", 1], ["C", 1]]
        assert _names(await _get(client, kind, limit=1, offset=1)) == ["C mój"]
        assert _names(await _get(client, kind, ids=second, limit=5)) == ["C mój"]
        assert _names(await _get(client, kind, exclude=first, limit=5)) == ["C mój"]
        assert _names(await _get(client, kind)) == ["B mój", "C mój"]


async def test_root_folder_page_keeps_items_from_invisible_folders(client, container):
    ann = await _user(client, "ania")
    bob = await _user(client, "bartek")
    for kind in ("processes", "agents"):
        await _as(client, container, ann)
        folder = (
            await client.post("/api/folders", json={"name": f"Ani {kind}", "scope": kind})
        ).json()["id"]
        r = await client.put(
            f"/api/sharing/folder/{folder}/visibility", json={"visibility": "private"}
        )
        assert r.status_code == 200, r.text
        item = await _create(client, kind, "Udostępniony z prywatnego folderu")
        r = await client.patch(f"/api/{kind}/{item}/meta", json={"folder_id": folder})
        assert r.status_code == 200, r.text
        share = {"processes": "process", "agents": "agent"}[kind]
        r = await client.put(f"/api/sharing/{share}/{item}/users", json={"user_ids": [bob]})
        assert r.status_code == 200, r.text
        await _as(client, container, bob)
        # okno wyboru pyta o katalog główny stronami: pozycja z cudzego folderu nie może w nim zniknąć
        assert _names(await _get(client, kind, folder_id="root", limit=20)) == [
            "Udostępniony z prywatnego folderu"
        ]


async def test_agent_text_searches_role_and_model(client):
    await _create(client, "agents", "Zosia")
    r = await client.post("/api/agents", json={"name": "Ola", "role": "Księgowa"})
    assert r.status_code == 201, r.text
    assert _names(await _get(client, "agents", text="księg", limit=10)) == ["Ola"]
    assert _names(await _get(client, "agents", text="zos", limit=10)) == ["Zosia"]


async def test_trigger_services_page_filters_and_hides_private(client, container):
    ann = await _user(client, "ania", "configurator")
    bob = await _user(client, "bartek", "configurator")

    async def hook(name: str, event: str) -> None:
        body = {"name": name, "kind": "webhook", "event_name": event}
        r = await client.post("/api/trigger-services", json=body)
        assert r.status_code == 201, r.text

    await hook("Publiczna nie", "ukryte")
    await _as(client, container, ann)
    await hook("Alfa", "faktura")
    await hook("Beta", "umowa")
    soap = {"name": "Co rano", "kind": "soap", "event_name": "raport"}
    assert (await client.post("/api/trigger-services", json=soap)).status_code == 201

    body = await _get(client, "trigger-services", limit=1, offset=1)
    assert body["total"] == 3 and _names(body) == ["Beta"]
    assert body["kinds"] == ["soap", "webhook"]
    assert _names(await _get(client, "trigger-services", kind="soap", limit=5)) == ["Co rano"]
    assert _names(await _get(client, "trigger-services", has_event=True, limit=5)) == [
        "Alfa",
        "Beta",
        "Co rano",
    ]
    assert _names(await _get(client, "trigger-services", event="umowa", limit=5)) == ["Beta"]
    await _as(client, container, bob)
    assert (await _get(client, "trigger-services", limit=5))["total"] == 0
