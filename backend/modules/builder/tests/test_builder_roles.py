# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzia Budowniczego dla ról: tworzenie i zmiana, bez uprawnień administracyjnych."""

from __future__ import annotations

import json

from modules import identity, mcp_gateway
from modules.builder.roles import CREATE_ROLE, LIST_ROLES, ROLE_TOOLS, UPDATE_ROLE
from modules.builder.tests.test_builder_resources import _call


async def _grant(container, client):
    await client.get("/api/agents")  # tworzy administratora
    async with container.db.sessionmaker() as s:
        uid = (await identity.resolve_principal(s)).user_id
        token = await mcp_gateway.issue(
            s,
            tools=[],
            builtins=list(ROLE_TOOLS),
            run_id="run-roles",
            agent_id="agent-roles",
            user_id=uid,
        )
        await s.commit()
    return {"Authorization": f"Bearer {token}"}


async def test_agent_creates_and_updates_role_without_admin_permissions(client, container):
    h = await _grant(container, client)
    err, text = await _call(client, h, CREATE_ROLE, name="Magazyn", permissions=["record.view"])
    assert not err, text
    role = json.loads(text)
    assert role["permissions"] == ["record.view"] and role["link"].endswith(role["id"])
    err, text = await _call(client, h, UPDATE_ROLE, id=role["id"], permissions=["process.run"])
    assert not err and json.loads(text)["permissions"] == ["process.run"], text
    err, text = await _call(client, h, LIST_ROLES)
    assert not err and "Magazyn" in text

    for name, args in (
        (CREATE_ROLE, {"name": "Szef", "permissions": ["user.manage"]}),
        (UPDATE_ROLE, {"id": role["id"], "permissions": ["server.execute"]}),
        (UPDATE_ROLE, {"id": "administrator", "name": "Inny"}),
    ):
        err, text = await _call(client, h, name, **args)
        assert err, text
