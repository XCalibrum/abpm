# SPDX-License-Identifier: LicenseRef-ABPM
"""Twórca i ostatni edytujący na elementach konfiguracji (domieszka ``Audited``)."""

from __future__ import annotations

from modules.identity.tests.test_auth import ADMIN_PW, _bearer, _seed

SKILL = {"name": "Skill testowy", "instructions": "x"}


async def _two_admins(client, container):
    await _seed(
        container,
        ("ania", ADMIN_PW, ["administrator"]),
        ("jan", ADMIN_PW, ["administrator"]),
    )
    container.settings.auth_enabled = True
    return await _bearer(client, "ania", ADMIN_PW), await _bearer(client, "jan", ADMIN_PW)


async def test_creator_and_last_editor_are_stamped_and_named(client, container):
    ania, jan = await _two_admins(client, container)
    created = await client.post("/api/skills", json=SKILL, headers=ania)
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["created_by"]["name"] == "ania" and body["updated_by"]["name"] == "ania"

    changed = await client.put(
        f"/api/skills/{body['id']}", json={**SKILL, "instructions": "y"}, headers=jan
    )
    assert changed.status_code == 200, changed.text
    after = (await client.get(f"/api/skills/{body['id']}", headers=jan)).json()
    assert after["created_by"]["name"] == "ania"
    assert after["updated_by"]["name"] == "jan"
    assert after["created_at"] and after["updated_at"]

    listed = (await client.get("/api/skills", headers=jan)).json()["items"]
    assert [i["updated_by"]["name"] for i in listed if i["id"] == body["id"]] == ["jan"]


async def test_folder_carries_creator(client, container):
    ania, _ = await _two_admins(client, container)
    folder = await client.post(
        "/api/folders", json={"name": "Moje", "scope": "agents"}, headers=ania
    )
    assert folder.status_code == 201, folder.text
    assert folder.json()["created_by"]["name"] == "ania"


async def test_missing_user_gives_null_not_error(client, container):
    from sqlalchemy import update

    from modules.agents.models import LibrarySkill

    ania, _ = await _two_admins(client, container)
    item = (await client.post("/api/skills", json=SKILL, headers=ania)).json()
    async with container.db.sessionmaker() as s:
        await s.execute(
            update(LibrarySkill)
            .where(LibrarySkill.id == item["id"])
            .values(updated_by="nieistnieje")
        )
        await s.commit()
    got = await client.get(f"/api/skills/{item['id']}", headers=ania)
    assert got.status_code == 200
    assert got.json()["updated_by"] is None and got.json()["created_by"]["name"] == "ania"
