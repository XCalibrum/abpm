# SPDX-License-Identifier: LicenseRef-ABPM
"""Źródło wiedzy „katalog”: nigdy katalog danych XBPM, poza listą dozwolonych tylko administrator."""

from __future__ import annotations

from pathlib import Path

from app.core import local_dirs
from modules import identity
from modules.identity import sessions

PASSWORD = "Atrapa-Testowa#7x9-test"


def _dir(value: str) -> dict[str, str]:
    return {"kind": "dir", "title": "Dokumenty", "value": value}


async def test_data_dir_and_its_parents_are_refused(client, settings, tmp_path):
    data = Path(settings.data_dir)
    docs = tmp_path / "docs"
    docs.mkdir()
    for value in (str(data), str(data / "runs"), str(tmp_path), "docs"):
        r = await client.post("/api/knowledge", json=_dir(value))
        assert r.status_code == 422, value
    ok = await client.post("/api/knowledge", json=_dir(str(docs)))
    assert ok.status_code == 201, ok.text


async def test_non_admin_needs_an_allowed_dir(client, container, settings, tmp_path):
    allowed, other = tmp_path / "wspolne", tmp_path / "inne"
    allowed.mkdir()
    other.mkdir()
    async with container.db.sessionmaker() as s:
        user = await identity.service.create_user(s, "ola", "ola", ["skill_author"])
        await sessions.set_password(s, user, PASSWORD)
        await s.commit()
    container.settings.auth_enabled = True
    r = await client.post(
        "/api/auth/login", json={"username": "ola", "password": PASSWORD, "bearer": True}
    )
    ola = {"Authorization": f"Bearer {r.json()['token']}"}
    client.cookies.clear()

    refused = await client.post("/api/knowledge", headers=ola, json=_dir(str(allowed)))
    assert refused.status_code == 422 and "administrator" in refused.text

    local_dirs.configure(settings.data_dir, [str(allowed)])
    try:
        inside = await client.post("/api/knowledge", headers=ola, json=_dir(str(allowed)))
        assert inside.status_code == 201, inside.text
        outside = await client.post("/api/knowledge", headers=ola, json=_dir(str(other)))
        assert outside.status_code == 422
    finally:
        local_dirs.configure(settings.data_dir)


async def test_writable_dir_reaches_runtime_and_only_admin_turns_it_on(
    client, container, settings, tmp_path
):
    from modules.agents import AgentSpec, knowledge_dirs, writable_knowledge_dirs

    project, docs = tmp_path / "projekt", tmp_path / "docs"
    project.mkdir()
    docs.mkdir()
    url = await client.post(
        "/api/knowledge",
        json={
            "kind": "url",
            "title": "Strona",
            "value": "https://example.com",
            "config": {"writable": True},
        },
    )
    assert url.status_code == 422
    rw = await client.post(
        "/api/knowledge",
        json={**_dir(str(project)), "title": "Projekt", "config": {"writable": True}},
    )
    ro = await client.post("/api/knowledge", json=_dir(str(docs)))
    assert rw.status_code == 201 and ro.status_code == 201, rw.text
    skill = await client.post(
        "/api/skills", json={"name": "Projekt", "knowledge": [rw.json()["id"], ro.json()["id"]]}
    )
    agent = await client.post(
        "/api/agents", json={"name": "Programista", "skills": [skill.json()["id"]]}
    )
    async with container.db.sessionmaker() as s:
        spec = AgentSpec.model_validate(agent.json()["spec"])
        assert await knowledge_dirs(s, spec) == [str(project), str(docs)]
        assert await writable_knowledge_dirs(s, spec) == [str(project)]

    local_dirs.configure(settings.data_dir, [str(tmp_path)])
    try:
        async with container.db.sessionmaker() as s:
            user = await identity.service.create_user(s, "ola", "ola", ["skill_author"])
            await sessions.set_password(s, user, PASSWORD)
            await s.commit()
        container.settings.auth_enabled = True
        r = await client.post(
            "/api/auth/login", json={"username": "ola", "password": PASSWORD, "bearer": True}
        )
        ola = {"Authorization": f"Bearer {r.json()['token']}"}
        client.cookies.clear()
        body = {**_dir(str(docs)), "title": "Moje", "config": {"writable": True}}
        refused = await client.post("/api/knowledge", headers=ola, json=body)
        assert refused.status_code == 422 and "administrator" in refused.text
        assert refused.json()["error"]["issues"][0]["path"] == "config.writable"
        plain = await client.post("/api/knowledge", headers=ola, json={**body, "config": {}})
        assert plain.status_code == 201, plain.text
    finally:
        local_dirs.configure(settings.data_dir)
