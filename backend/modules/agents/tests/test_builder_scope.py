# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

from modules.agents import AgentSpec, SkillIn
from modules.identity import principal_for
from modules.identity.models import User


async def _as(client, container, user_id: str) -> None:
    async with container.db.sessionmaker() as s:
        user = await s.get(User, user_id)
        client._transport.app.state.identity_stub_principal = await principal_for(s, user)


async def _admin(client, container) -> None:
    from modules.identity import resolve_principal

    async with container.db.sessionmaker() as s:
        client._transport.app.state.identity_stub_principal = await resolve_principal(s)


def test_old_json_loads_and_duplicate_scope_rejected():
    assert (
        "builder"
        not in AgentSpec.model_validate({"name": "Stary agent", "builder": []}).model_dump()
    )
    assert SkillIn.model_validate({"name": "Stary skill"}).builder == []
    try:
        SkillIn.model_validate({"name": "Skill", "builder": ["agents", "agents"]})
    except ValueError as exc:
        assert "powtórzony" in str(exc)
    else:
        raise AssertionError("duplikat zakresu powinien być odrzucony")


async def _skill(client, name: str, scopes: list[str]):
    return await client.post("/api/skills", json={"name": name, "builder": scopes})


async def test_scope_lives_on_skill_and_agent_gets_it_from_skills(client):
    skill = await _skill(client, "Architektura", ["services", "agents"])
    assert skill.status_code == 201 and skill.json()["builder"] == ["services", "agents"]
    other = await _skill(client, "Agenci", ["agents", "processes"])
    agent = await client.post(
        "/api/agents",
        json={"name": "Architekt", "skills": [skill.json()["id"], other.json()["id"]]},
    )
    assert agent.status_code == 201, agent.text
    assert agent.json()["effective_builder"] == [
        {"key": "services", "via": ["Architektura"]},
        {"key": "agents", "via": ["Architektura", "Agenci"]},
        {"key": "processes", "via": ["Agenci"]},
    ]


async def _public_skill(client, name: str, scopes: list[str]) -> str:
    """Cudzy skill da się przypiąć dopiero po udostępnieniu."""
    skill_id = (await _skill(client, name, scopes)).json()["id"]
    await client.patch(f"/api/skills/{skill_id}/meta", json={"visibility": "public"})
    return skill_id


async def test_cannot_grant_scope_without_own_permission(client, container):
    services = await _public_skill(client, "Usługi", ["services"])
    # process_author ma agent.manage i process.manage, ale nie service.manage ani skill.manage
    users = await client.post("/api/users", json={"username": "ania", "roles": ["process_author"]})
    await _as(client, container, users.json()["id"])
    forbidden = await client.post("/api/agents", json={"name": "Inny", "skills": [services]})
    assert forbidden.status_code == 422
    issue = forbidden.json()["error"]["issues"][0]
    assert issue["code"] == "agents.builder_forbidden" and issue["path"] == "skills.0"
    await _admin(client, container)
    flows = await _public_skill(client, "Procesy", ["processes", "agents"])
    await _as(client, container, users.json()["id"])
    allowed = await client.post("/api/agents", json={"name": "Inny", "skills": [flows]})
    assert allowed.status_code == 201, allowed.text
    # dodanie skilla z zakresem bez uprawnienia przy edycji własnego agenta też jest odrzucane
    mine = allowed.json()["id"]
    spec = {"name": "Inny", "skills": [flows, services]}
    assert (await client.put(f"/api/agents/{mine}", json=spec)).status_code == 422
    # zdjęcie skilla i zmiana innych pól jest dozwolona
    assert (
        await client.put(f"/api/agents/{mine}", json={"name": "Inny", "role": "Projektant"})
    ).status_code == 200


async def test_skill_scope_needs_own_permission(client, container):
    users = await client.post("/api/users", json={"username": "ola", "roles": ["skill_author"]})
    await _as(client, container, users.json()["id"])
    # skill_author ma skill.manage, ale nie service.manage
    denied = await _skill(client, "Usługi", ["services"])
    assert denied.status_code == 422 and "agents.builder_forbidden" in denied.text
    own = await _skill(client, "Skille", ["skills"])
    assert own.status_code == 201, own.text
    body = {"name": "Skille", "builder": ["skills", "services"]}
    assert (await client.put(f"/api/skills/{own.json()['id']}", json=body)).status_code == 422
