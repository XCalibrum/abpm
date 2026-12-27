# SPDX-License-Identifier: LicenseRef-ABPM
"""Strony list procesów, agentów i usług wyzwalających: uprawnienia przed stroną, ``ids``, ``exclude`` i foldery."""

from __future__ import annotations

from app.core import listing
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


async def _start_process(
    client, name: str, *, trigger: str = "manual", publish: bool = True
) -> str:
    agent = await _create(client, "agents", f"Agent {name}")
    process_id = await _create(client, "processes", name)
    spec = {
        "name": name,
        "trigger": {"kind": trigger},
        "pools": [{"id": "p", "agent_id": agent}],
        "steps": [
            {"id": "a", "pool": "p", "kind": "task", "title": "Praca", "instructions": "Zrób"},
            {"id": "z", "pool": "p", "kind": "end", "title": "Koniec"},
        ],
        "edges": [{"id": "e", "source": "a", "target": "z"}],
        "start": "a",
    }
    r = await client.put(f"/api/processes/{process_id}", json=spec)
    assert r.status_code == 200, r.text
    if publish:
        r = await client.post(f"/api/processes/{process_id}/publish", json={})
        assert r.status_code == 200, r.text
    return process_id


async def test_startable_processes(client) -> None:
    """``startable=true``: tylko opublikowane, bez uwag i ze startem dla człowieka, liczone przed stroną."""
    ready = [await _start_process(client, f"Gotowy {i}") for i in range(3)]
    await _start_process(client, "Szkic", publish=False)
    await _start_process(client, "Pomocniczy", trigger="process")
    broken = await _start_process(client, "Zepsuty szkic po publikacji")
    spec = (await client.get(f"/api/processes/{broken}")).json()["spec"]
    spec["steps"] = []
    assert (await client.put(f"/api/processes/{broken}", json=spec)).status_code == 200

    page = (await client.get("/api/processes", params={"startable": "true", "limit": 2})).json()
    # szkic z uwagami nie chowa procesu: startuje opublikowana wersja
    assert page["total"] == 4
    assert [p["name"] for p in page["items"]] == ["Gotowy 0", "Gotowy 1"]
    found = (
        await client.get("/api/processes", params={"startable": "true", "q": "gotowy", "limit": 20})
    ).json()
    assert {p["id"] for p in found["items"]} == set(ready)


async def test_list_without_limit_returns_first_page(client, monkeypatch):
    """Bez ``limit`` wychodzi jedna strona, a ``total`` i ``offset`` pozwalają dojść do reszty."""
    monkeypatch.setattr(listing, "MAX_PAGE", 2)
    for kind in ("processes", "agents"):
        for i in range(3):
            await _create(client, kind, f"Pozycja {i}")
        page = await _get(client, kind)
        assert _names(page) == ["Pozycja 0", "Pozycja 1"] and page["total"] == 3
        assert _names(await _get(client, kind, offset=2)) == ["Pozycja 2"]
