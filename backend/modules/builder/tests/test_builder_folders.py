# SPDX-License-Identifier: LicenseRef-ABPM
"""Budowniczy i foldery: parametr ``folder`` (A/B/C) przy tworzeniu i narzędzie przenoszenia."""

from __future__ import annotations

import json

from modules import identity, mcp_gateway
from modules.builder.folders import FOLDER_TOOL
from modules.builder.tests.test_builder_resources import _call, agent_spec

TOOLS = ["builder_create_skill", "builder_create_agent", "builder_create_service", FOLDER_TOOL]


async def _headers(container, client, role: str | None = None):
    await client.get("/api/agents")  # tworzy administratora
    async with container.db.sessionmaker() as s:
        if role:
            user = identity.User(username=f"u-{role}", display_name=role)
            s.add(user)
            await s.flush()
            s.add(identity.UserRole(user_id=user.id, role=role))
            uid = user.id
        else:
            uid = (await identity.resolve_principal(s)).user_id
        token = await mcp_gateway.issue(
            s, tools=[], builtins=TOOLS, run_id="run-f", agent_id="agent-f", user_id=uid
        )
        await s.commit()
    return {"Authorization": f"Bearer {token}"}


async def _folders(client, scope: str) -> dict[str, dict]:
    items = (await client.get(f"/api/folders?scope={scope}")).json()["items"]
    return {i["name"]: i for i in items}


async def test_create_puts_new_resources_into_a_folder_path_and_move_changes_it(client, container):
    h = await _headers(container, client)
    err, text = await _call(
        client, h, "builder_create_skill", name="Raport", instructions="x", folder="Klienci/Faktury"
    )
    assert not err, text
    out = json.loads(text)
    assert out["folder"] == "Klienci/Faktury" and "folder_error" not in out
    made = await _folders(client, "skills")
    assert (
        set(made) == {"Klienci", "Faktury"}
        and made["Faktury"]["parent_id"] == made["Klienci"]["id"]
    )
    skill = (await client.get(f"/api/skills/{out['id']}")).json()
    assert skill["folder_id"] == made["Faktury"]["id"]
    # agent ma własne drzewo folderów, a nazwa „Klienci” w drzewie skilli nie koliduje z nim
    err, text = await _call(
        client, h, "builder_create_agent", spec=agent_spec("Księgowy"), folder="Klienci"
    )
    assert not err, text
    assert set(await _folders(client, "agents")) == {"Klienci"}
    # ponowne użycie ścieżki nie dubluje folderów
    err, text = await _call(
        client, h, "builder_create_skill", name="Drugi", instructions="x", folder="Klienci/Faktury"
    )
    assert not err, text
    assert len(await _folders(client, "skills")) == 2
    # przeniesienie: do innego folderu i z powrotem do katalogu głównego
    err, text = await _call(
        client, h, FOLDER_TOOL, kind="skill", id=out["id"], folder="Archiwum/2026"
    )
    assert not err and json.loads(text)["folder"] == "Archiwum/2026", text
    assert (await client.get(f"/api/skills/{out['id']}")).json()["folder_id"] is not None
    err, text = await _call(client, h, FOLDER_TOOL, kind="skill", id=out["id"], folder="")
    assert not err, text
    assert (await client.get(f"/api/skills/{out['id']}")).json()["folder_id"] is None


async def test_folder_errors_are_reported_without_losing_the_created_resource(client, container):
    h = await _headers(container, client)
    deep = "/".join(f"p{i}" for i in range(8))
    err, text = await _call(
        client, h, "builder_create_skill", name="Głęboki", instructions="x", folder=deep
    )
    assert not err, text
    out = json.loads(text)
    assert "folder_error" in out and out["id"]
    assert (await client.get(f"/api/skills/{out['id']}")).status_code == 200
    err, text = await _call(client, h, FOLDER_TOOL, kind="nieznany", id="x", folder="A")
    assert err and "kind" in text
    err, text = await _call(client, h, FOLDER_TOOL, kind="skill", id="nie-ma", folder="A")
    assert err


async def test_user_without_permission_cannot_move_into_folders(client, container):
    h = await _headers(container, client)
    err, text = await _call(client, h, "builder_create_skill", name="S", instructions="x")
    skill = json.loads(text)["id"]
    weak = await _headers(container, client, role="executor")
    err, text = await _call(client, weak, FOLDER_TOOL, kind="skill", id=skill, folder="A")
    assert err and "uprawnienia" in text


async def test_skill_with_screen_control_group(client, container):
    """„Obsługa ekranu” (grupa ``view``) jest do włączenia na skillu także przez Budowniczego."""
    h = await _headers(container, client)
    err, text = await _call(
        client, h, "builder_create_skill", name="Ekran", instructions="x", builtin_tools=["view"]
    )
    assert not err, text
    skills = (await client.get("/api/skills")).json()["items"]
    assert next(k for k in skills if k["name"] == "Ekran")["builtin_tools"] == ["view"]
