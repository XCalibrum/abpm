# SPDX-License-Identifier: LicenseRef-ABPM
"""„Zarządzanie systemem”: czat na ekranie woła API z prawami człowieka, wrażliwe zmiany czekają na „Wykonaj”."""

from __future__ import annotations

from typing import Any

import pytest

from app.core.errors import DomainError, Forbidden
from modules import identity
from modules.identity import Permission
from modules.view_assistant import system
from modules.view_assistant.tests.test_view_assistant import TAB, World

COMMAND = {
    "id": "wersja_gita",
    "name": "wersja_gita",
    "description": "Pokazuje wersję gita",
    "executable": "git",
    "args": ["--version"],
}


async def _with_system(world: World) -> None:
    skill = await world.client.post(
        "/api/skills", json={"name": "Admin", "builtin_tools": ["view", "system"]}
    )
    assert skill.status_code == 201, skill.text
    agent = await world.client.post(
        "/api/agents", json={"name": "Zarządca", "skills": [skill.json()["id"]]}
    )
    world.agent = agent.json()["id"]


async def _confirms(world: World) -> list[dict[str, Any]]:
    r = await world.client.get(f"/api/view-assistant/conversations/{world.conv}/actions?tab={TAB}")
    return r.json()["confirms"]


async def test_without_the_skill_the_agent_says_what_is_missing(world: World, fake) -> None:  # type: ignore[no-untyped-def]
    run = await world.say()
    assert "mcp__abpm__sys_call" not in fake.specs[-1].allowed_tools
    assert "Zarządzanie systemem" in fake.specs[-1].system_prompt
    with pytest.raises(DomainError, match=r"settings\.manage"):
        await world.call(run, "sys_call", method="GET", path="/api/agents")


async def test_adds_a_sub_agent_to_an_existing_agent(world: World, fake) -> None:  # type: ignore[no-untyped-def]
    helper = (await world.client.post("/api/agents", json={"name": "Pod"})).json()["id"]
    main = (await world.client.post("/api/agents", json={"name": "Główny"})).json()["id"]
    await _with_system(world)
    run = await world.say()
    assert "mcp__abpm__sys_call" in fake.specs[-1].allowed_tools

    found = await world.call(run, "sys_find", method="PUT", path="/api/agents/{agent_id}")
    assert "sub_agents" in found["operations"][0]["body"]
    now = await world.call(run, "sys_call", method="GET", path=f"/api/agents/{main}")
    spec = {**now["data"]["spec"], "sub_agents": [{"agent_id": helper}]}
    saved = await world.call(run, "sys_call", method="PUT", path=f"/api/agents/{main}", body=spec)
    assert saved["ok"], saved
    after = (await world.client.get(f"/api/agents/{main}")).json()
    assert after["spec"]["sub_agents"][0]["agent_id"] == helper


async def test_local_command_waits_for_the_button(world: World) -> None:
    await _with_system(world)
    run = await world.say()
    asked = await world.call(
        run, "sys_call", method="POST", path="/api/local-commands", body=COMMAND
    )
    assert "NIE wykonane" in asked["status"]
    assert (await world.client.get("/api/local-commands")).json()["items"] == []

    [waiting] = await _confirms(world)
    assert waiting["request"] == "POST /api/local-commands" and "wersja_gita" in waiting["details"]
    r = await world.client.post(
        f"/api/view-assistant/actions/{waiting['id']}/confirm", json={"accept": True}
    )
    assert r.status_code == 200 and r.json()["status"] == "done", r.text
    assert "wersja_gita" in (await world.client.get("/api/local-commands")).text


async def test_refusals_name_the_permission_and_closed_paths(world: World) -> None:
    await _with_system(world)
    run = await world.say()
    for path in (
        "/api/view-assistant/actions/x/confirm",
        "/api/auth/password",
        "/api/conversations/x/messages",
    ):
        with pytest.raises(DomainError, match="nie woła"):
            await world.call(run, "sys_call", method="POST", path=path, body={})
    with pytest.raises(DomainError, match="Haseł"):
        await world.call(run, "sys_call", method="POST", path="/api/users", body={"password": "x"})
    nobody = identity.Principal(user_id="u", username="u", display_name="U")
    with pytest.raises(Forbidden, match=r"command\.manage"):
        nobody.require(Permission.COMMAND_MANAGE)


def test_what_waits_and_what_is_foreign() -> None:
    assert system.needs_confirm("DELETE", "/api/agents/1")
    assert system.needs_confirm("POST", "/api/users")
    assert not system.needs_confirm("PUT", "/api/agents/1")
    assert not system.foreign_read("/api/agents/1")
    assert system.foreign_read("/api/process-runs/1")
    assert system.foreign_read("/api/objects/1/records")
    assert system.masked({"client_secret": "abc", "credential_id": "c1"}) == {
        "client_secret": "***",
        "credential_id": "c1",
    }


async def test_call_runs_with_that_persons_rights(world: World) -> None:
    async with world.container.db.sessionmaker() as s:
        user = identity.User(username="wykonawca", display_name="Wykonawca")
        s.add(user)
        await s.flush()
        s.add(identity.UserRole(user_id=user.id, role="executor"))
        uid = user.id
        await s.commit()
    app = world.container.app_ref[0]
    me = await system.perform(app, uid, "GET", "/api/me", {}, None)
    assert me["data"]["username"] == "wykonawca"
    answer = await system.perform(app, uid, "POST", "/api/local-commands", {}, COMMAND)
    assert answer["status"] == 403
    assert "command.manage" in system.error_message(answer)


@pytest.mark.parametrize(
    "path",
    [
        "/api/processes/p/publish",
        "/api/objects/o/publish",
        "/api/pages/p/publish",
        "/api/pages/p/shares",
        "/api/pages/p/discard-draft",
        "/api/objects/o/api",
        "/api/process-runs/delete",
        "/api/process-runs/r/discard",
        "/api/runs",
        "/api/limits",
        "/api/services/s/operations/o/call",
        "/api/guests/x/y/invite",
        "/api/guest-catalog/people",
        "/api/compiler/programs/p",
        "/api/agents/packages/s/install",
    ],
)
def test_grants_publishing_and_deleting_wait_for_the_button(path: str) -> None:
    assert system.needs_confirm("POST", path)


def test_ordinary_edits_stay_direct() -> None:
    for path in ("/api/processes", "/api/agents/a", "/api/objects/o/records", "/api/process-runs"):
        assert not system.needs_confirm("POST", path), path


def test_other_agent_chats_are_closed() -> None:
    for path in (
        "/api/processes/p/assistant",
        "/api/page-helper/p",
        "/api/agents/a/conversations",
        "/api/pages/p/components/c/chat/x/messages",
    ):
        assert system.closed(path), path


async def test_adding_a_skill_to_an_agent_waits_for_the_button(world: World) -> None:
    skill = (await world.client.post("/api/skills", json={"name": "Nowy"})).json()["id"]
    target = (await world.client.post("/api/agents", json={"name": "Cel"})).json()["id"]
    await _with_system(world)
    run = await world.say()
    spec = (await world.client.get(f"/api/agents/{target}")).json()["spec"]
    asked = await world.call(
        run,
        "sys_call",
        method="PUT",
        path=f"/api/agents/{target}",
        body={**spec, "skills": [skill]},
    )
    assert "NIE wykonane" in asked["status"]
    after = (await world.client.get(f"/api/agents/{target}")).json()
    assert after["spec"]["skills"] == []
