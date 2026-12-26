# SPDX-License-Identifier: LicenseRef-ABPM
"""Lista agentów: filtry po konfiguracji, strony, litera, foldery i uprawnienia."""

from __future__ import annotations

from modules import identity
from modules.identity import sessions

PASSWORD = "Atrapa-Testowa#7x9-test"


async def _agent(client, name: str, headers=None, **extra) -> str:
    r = await client.post("/api/agents", json={"name": name, **extra}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _list(client, headers=None, **params):
    r = await client.get("/api/agents", params=params, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def _names(body) -> list[str]:
    return [a["name"] for a in body["items"]]


async def test_filters_by_model_effort_skill_and_sub_agents(client):
    skill = (await client.post("/api/skills", json={"name": "Raporty"})).json()["id"]
    helper = await _agent(client, "Zbyszek", model="haiku")
    await _agent(client, "Ala", model="opus", effort="high", skills=[skill])
    await _agent(client, "Ola", sub_agents=[{"agent_id": helper}])

    assert _names(await _list(client, model="opus")) == ["Ala"]
    assert _names(await _list(client, model="@default")) == ["Ola"]
    assert _names(await _list(client, effort="high")) == ["Ala"]
    assert _names(await _list(client, effort="@default")) == ["Ola", "Zbyszek"]
    assert _names(await _list(client, skill=skill)) == ["Ala"]
    assert _names(await _list(client, sub_agents=True)) == ["Ola"]
    assert _names(await _list(client, sub_agents=False)) == ["Ala", "Zbyszek"]
    assert _names(await _list(client, sub_agents=False, q="zby")) == ["Zbyszek"]
    everything = await _list(client)
    assert everything["models"] == ["@default", "haiku", "opus"]
    assert everything["total"] == everything["all_total"] == 3
    assert (await client.get("/api/agents", params={"effort": "huge"})).status_code == 422


async def test_pages_letters_sorting_and_folders(client):
    for name in ["Łucja", "Lena", "Adam", "Ćma", "Cezary", "7 krasnali"]:
        await _agent(client, name)
    folder = (await client.post("/api/folders", json={"name": "Zespół", "scope": "agents"})).json()[
        "id"
    ]
    inside = await _agent(client, "Wewnątrz")
    await client.patch(f"/api/agents/{inside}/meta", json={"folder_id": folder})

    page = await _list(client, in_folder="root", limit=2, offset=2)
    assert _names(page) == ["Cezary", "Ćma"]
    assert page["total"] == 6 and page["all_total"] == 7
    assert page["letters"] == [["A", 1], ["C", 2], ["L", 2], ["#", 1]]
    assert page["folder_counts"] == {folder: 1}
    assert _names(await _list(client, in_folder="root", letter="L")) == ["Lena", "Łucja"]
    assert _names(await _list(client, in_folder=folder, limit=10)) == ["Wewnątrz"]
    assert _names(await _list(client, q="wewn", limit=10)) == ["Wewnątrz"]
    assert _names(await _list(client, sort="created", limit=1)) == ["Wewnątrz"]
    assert _names(await _list(client, sort="name", dir="desc", limit=2)) == ["Wewnątrz", "Łucja"]
    empty = await _list(client, limit=0)
    assert empty["items"] == [] and empty["total"] == 7


async def test_filters_and_facets_respect_visibility(client, container):
    async with container.db.sessionmaker() as s:
        for username, role in [("autor", "administrator"), ("widz", "configurator")]:
            user = await identity.service.create_user(s, username, username, [role])
            await sessions.set_password(s, user, PASSWORD)
        await s.commit()
    container.settings.auth_enabled = True

    async def bearer(username: str) -> dict[str, str]:
        body = {"username": username, "password": PASSWORD, "bearer": True}
        token = (await client.post("/api/auth/login", json=body)).json()["token"]
        return {"Authorization": f"Bearer {token}"}

    author = await bearer("autor")
    viewer = await bearer("widz")
    client.cookies.clear()
    folder = (
        await client.post("/api/folders", json={"name": "Cudzy", "scope": "agents"}, headers=author)
    ).json()["id"]
    await _agent(client, "Tajny", headers=author, model="opus")
    shared = await _agent(client, "Jawny", headers=author, model="haiku")
    r = await client.patch(
        f"/api/agents/{shared}/meta",
        json={"visibility": "public", "folder_id": folder},
        headers=author,
    )
    assert r.status_code == 200, r.text

    seen = await _list(client, headers=viewer, limit=10)
    assert _names(seen) == ["Jawny"] and seen["all_total"] == 1
    assert seen["models"] == ["haiku"]
    assert _names(await _list(client, headers=viewer, model="opus", limit=10)) == []
    # folder domyślnie widzą wszyscy, więc element leży w nim także u widza
    assert _names(await _list(client, headers=viewer, in_folder="root", limit=10)) == []
    assert _names(await _list(client, headers=viewer, in_folder=folder, limit=10)) == ["Jawny"]
    # prywatny folder ukrywa publiczny element, także w licznikach i filtrach
    r = await client.put(
        f"/api/sharing/folder/{folder}/visibility", json={"visibility": "private"}, headers=author
    )
    assert r.status_code == 200, r.text
    hidden = await _list(client, headers=viewer, limit=10)
    assert hidden["items"] == [] and hidden["all_total"] == 0 and hidden["models"] == []
    assert hidden["folder_counts"] == {}
