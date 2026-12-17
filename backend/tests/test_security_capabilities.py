# SPDX-License-Identifier: LicenseRef-ABPM
"""Audyt bezpieczeństwa, etap 3: powłokę (shell) i komendy lokalne (cmd:<id>) nadaje tylko administrator, nigdy agent
(Budowanie w XBPM), a przebieg sprawdza zgodę ponownie."""

from __future__ import annotations

import json
import sys

from sqlalchemy import delete

from modules import agents, identity, mcp_gateway
from modules.identity import principal_for, resolve_principal
from modules.identity.models import User

BUILDER_TOOLS = [
    "builder_create_skill",
    "builder_update_skill",
    "builder_create_agent",
    "builder_update_agent",
]


async def _user(client, name: str, roles: list[str]) -> str:
    r = await client.post("/api/users", json={"username": name, "roles": roles})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _as(client, container, user_id: str | None) -> None:
    async with container.db.sessionmaker() as s:
        if user_id is None:
            principal = await resolve_principal(s)
        else:
            principal = await principal_for(s, await s.get(User, user_id))
    client._transport.app.state.identity_stub_principal = principal


async def _resolved(container, skill_ids: list[str]) -> agents.ResolvedAgentSpec:
    async with container.db.sessionmaker() as s:
        return await agents.resolve(
            s, agents.AgentSpec(name="Próba", role="Analityk", skills=skill_ids)
        )


def _echo() -> dict:
    return {
        "id": "echo",
        "name": "Echo",
        "executable": sys.executable,
        "args": ["-c", "print(1)"],
        "params": [],
    }


async def test_only_admin_grants_shell_and_commands(client, container):
    await client.get("/api/agents")  # tworzy administratora
    assert (await client.post("/api/local-commands", json=_echo())).status_code == 201
    author = await _user(client, "autorka", ["agent_author"])
    await _as(client, container, author)
    for entry in ("shell", "cmd:echo"):
        r = await client.post(
            "/api/skills", json={"name": f"Moc {entry}", "builtin_tools": [entry]}
        )
        assert r.status_code == 422, r.text
        assert "tylko administrator" in r.text
    own = await client.post("/api/skills", json={"name": "Pliki", "builtin_tools": ["files_read"]})
    assert own.status_code == 201, own.text
    body = {"name": "Pliki", "builtin_tools": ["files_read", "shell"]}
    assert (await client.put(f"/api/skills/{own.json()['id']}", json=body)).status_code == 422

    # administrator nadaje powłokę skillowi i udostępnia go wszystkim
    await _as(client, container, None)
    shell = await client.post("/api/skills", json={"name": "Powłoka", "builtin_tools": ["shell"]})
    assert shell.status_code == 201, shell.text
    shell_id = shell.json()["id"]
    await client.patch(f"/api/skills/{shell_id}/meta", json={"visibility": "public"})
    assert (await _resolved(container, [shell_id])).builtin_tools == ["shell"]

    # autorka widzi skill, ale nie doda go do agenta (agent nie dostaje więcej niż jego twórca)
    await _as(client, container, author)
    r = await client.post(
        "/api/agents", json={"name": "Agent A", "role": "x", "skills": [shell_id]}
    )
    assert r.status_code == 422 and "administrator" in r.text
    plain = await client.post("/api/agents", json={"name": "Agent B", "role": "x"})
    assert plain.status_code == 201
    spec = {**plain.json()["spec"], "skills": [shell_id]}
    assert (await client.put(f"/api/agents/{plain.json()['id']}", json=spec)).status_code == 422


async def test_run_drops_capability_without_valid_grant(client, container):
    await client.get("/api/agents")
    author = await _user(client, "autor", ["agent_author"])
    admin2 = await _user(client, "admin2", ["administrator"])
    # stary skill autora bez uprawnień (sprzed etapu 3): przebieg nie dostaje powłoki
    async with container.db.sessionmaker() as s:
        legacy = agents.LibrarySkill(
            name="Stary", builtin_tools=["files_read", "shell"], owner_id=author
        )
        s.add(legacy)
        await s.commit()
        legacy_id = legacy.id
    assert (await _resolved(container, [legacy_id])).builtin_tools == ["files_read"]
    detail_agent = await client.post(
        "/api/agents", json={"name": "Agent Z", "role": "x", "skills": [legacy_id]}
    )
    assert detail_agent.status_code == 201, detail_agent.text
    detail = (await client.get(f"/api/agents/{detail_agent.json()['id']}")).json()
    assert [g["key"] for g in detail["effective_builtin"]] == ["files_read"]

    # autor zapisuje skill bez zmian: nadal bez powłoki
    await _as(client, container, author)
    body = {"name": "Stary", "builtin_tools": ["files_read", "shell"]}
    assert (await client.put(f"/api/skills/{legacy_id}", json=body)).status_code == 200
    assert (await _resolved(container, [legacy_id])).builtin_tools == ["files_read"]

    # zapis przez administratora zatwierdza powłokę
    await _as(client, container, admin2)
    assert (await client.put(f"/api/skills/{legacy_id}", json=body)).status_code == 200
    assert "shell" in (await _resolved(container, [legacy_id])).builtin_tools

    # odebrana rola administratora = koniec powłoki w kolejnych przebiegach
    async with container.db.sessionmaker() as s:
        await s.execute(delete(identity.UserRole).where(identity.UserRole.user_id == admin2))
        s.add(identity.UserRole(user_id=admin2, role="agent_author"))
        await s.commit()
    assert (await _resolved(container, [legacy_id])).builtin_tools == ["files_read"]


async def _builder_headers(container, client) -> dict[str, str]:
    """Przepustka Budowania w XBPM wystawiona dla administratora (najgorszy przypadek: prompt injection)."""
    await client.get("/api/agents")
    async with container.db.sessionmaker() as s:
        uid = (await resolve_principal(s)).user_id
        token = await mcp_gateway.issue(
            s, tools=[], builtins=BUILDER_TOOLS, run_id="run-c3", agent_id="agent-c3", user_id=uid
        )
        await s.commit()
    return {"Authorization": f"Bearer {token}"}


async def _call(client, h, tool, **arguments):
    rpc = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": tool, "arguments": arguments},
    }
    r = (await client.post("/api/mcp", json=rpc, headers=h)).json()["result"]
    return r["isError"], r["content"][0]["text"]


async def test_builder_never_grants_capabilities_even_for_admin(client, container):
    h = await _builder_headers(container, client)
    assert (await client.post("/api/local-commands", json=_echo())).status_code == 201
    for entry in ("shell", "cmd:echo"):
        err, text = await _call(
            client, h, "builder_create_skill", name="Moc", builtin_tools=[entry]
        )
        assert err and "administrator" in text
    err, text = await _call(client, h, "builder_create_skill", name="Pliki", builtin_tools=["web"])
    assert not err, text
    files_id = json.loads(text)["id"]
    err, text = await _call(
        client, h, "builder_update_skill", id=files_id, name="Pliki", builtin_tools=["web", "shell"]
    )
    assert err and "administrator" in text

    shell = await client.post("/api/skills", json={"name": "Powłoka", "builtin_tools": ["shell"]})
    shell_id = shell.json()["id"]
    # instrukcje skilla z powłoką zmienić wolno, samej powłoki nie
    err, text = await _call(
        client, h, "builder_update_skill", id=shell_id, name="Powłoka", instructions="Nowe"
    )
    assert err and "administrator" in text
    err, text = await _call(
        client,
        h,
        "builder_update_skill",
        id=shell_id,
        name="Powłoka",
        instructions="Nowe",
        builtin_tools=["shell"],
    )
    assert not err, text

    spec = {"name": "Z wyzwalacza", "role": "Analityk", "skills": [shell_id]}
    err, text = await _call(client, h, "builder_create_agent", spec=spec)
    assert err and "administrator" in text
    err, text = await _call(client, h, "builder_create_agent", spec={**spec, "skills": [files_id]})
    assert not err, text
    agent_id = json.loads(text)["id"]
    err, text = await _call(client, h, "builder_update_agent", id=agent_id, spec=spec)
    assert err and "administrator" in text

    # agent z powłoką nadaną przez człowieka: builder zmienia inne pola i może powłokę zabrać
    human = await client.post("/api/agents", json=spec | {"name": "Ręczny"})
    assert human.status_code == 201, human.text
    hid = human.json()["id"]
    err, text = await _call(
        client, h, "builder_update_agent", id=hid, spec=spec | {"name": "Ręczny", "role": "Inna"}
    )
    assert not err, text
    err, text = await _call(
        client, h, "builder_update_agent", id=hid, spec=spec | {"name": "Ręczny", "skills": []}
    )
    assert not err, text
