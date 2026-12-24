# SPDX-License-Identifier: LicenseRef-ABPM
"""Foldery: domyślnie publiczne, prywatny ukrywa też publiczne elementy w środku, udostępnienie otwiera."""

from __future__ import annotations

from modules.sharing.tests.test_sharing import users  # noqa: F401


async def _setup(client, ola):
    top = (
        await client.post("/api/folders", headers=ola, json={"name": "Kadry", "scope": "skills"})
    ).json()
    sub = (
        await client.post(
            "/api/folders",
            headers=ola,
            json={"name": "Umowy", "scope": "skills", "parent_id": top["id"]},
        )
    ).json()
    skill = (
        await client.post("/api/skills", headers=ola, json={"name": "Analiza", "instructions": "x"})
    ).json()
    await client.put(
        f"/api/sharing/skill/{skill['id']}/visibility", headers=ola, json={"visibility": "public"}
    )
    moved = await client.patch(
        f"/api/skills/{skill['id']}/meta", headers=ola, json={"folder_id": sub["id"]}
    )
    assert moved.status_code == 200, moved.text
    return top, sub, skill


async def _folders(client, who) -> set[str]:
    r = await client.get("/api/folders?scope=skills", headers=who)
    return {f["name"] for f in r.json()["items"]}


async def _skills(client, who) -> set[str]:
    return {i["id"] for i in (await client.get("/api/skills", headers=who)).json()["items"]}


async def test_folder_is_public_by_default_and_private_hides_its_content(client, users):  # noqa: F811
    ola, jan, ewa, ids = users
    top, _sub, skill = await _setup(client, ola)
    assert top["visibility"] == "public" and top["editable"]
    assert await _folders(client, jan) == {"Kadry", "Umowy"}
    assert skill["id"] in await _skills(client, jan)
    # cudzego folderu nie da się zmienić
    r = await client.put(f"/api/folders/{top['id']}", headers=jan, json={"name": "Moje"})
    assert r.status_code == 404

    r = await client.put(
        f"/api/sharing/folder/{top['id']}/visibility", headers=ola, json={"visibility": "private"}
    )
    assert r.status_code == 200, r.text
    assert await _folders(client, jan) == set()
    assert skill["id"] not in await _skills(client, jan)
    assert (await client.get(f"/api/skills/{skill['id']}", headers=jan)).status_code == 404
    assert skill["id"] in await _skills(client, ola)

    await client.put(
        f"/api/sharing/folder/{top['id']}/users", headers=ola, json={"user_ids": [ids["jan"]]}
    )
    assert await _folders(client, jan) == {"Kadry", "Umowy"}
    assert skill["id"] in await _skills(client, jan)
    assert await _folders(client, ewa) == set()


async def test_explicit_share_of_element_beats_private_folder(client, users):  # noqa: F811
    ola, jan, _ewa, ids = users
    top, _sub, skill = await _setup(client, ola)
    await client.put(
        f"/api/sharing/folder/{top['id']}/visibility", headers=ola, json={"visibility": "private"}
    )
    await client.put(
        f"/api/sharing/skill/{skill['id']}/users", headers=ola, json={"user_ids": [ids["jan"]]}
    )
    assert skill["id"] in await _skills(client, jan)
