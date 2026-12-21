# SPDX-License-Identifier: LicenseRef-ABPM
"""Budowniczy: grupy użytkowników do przydziału zadań i opis zadania do odhaczenia w schemacie."""

from __future__ import annotations

import json

from modules import builder, identity, mcp_gateway
from modules.agents import ResolvedAgentSpec
from modules.builder.tests.test_builder_base import _call


async def test_list_groups_returns_ids_for_assignees(client, container):
    async with container.db.sessionmaker() as s:
        await identity.groups.create(s, "Serwis")
        admin = await identity.resolve_principal(s)
        token = await mcp_gateway.issue(
            s,
            tools=[],
            builtins=["builder_list_groups", "builder_get_schema"],
            run_id="r",
            agent_id="a",
            user_id=admin.user_id,
        )
        await s.commit()
    h = {"Authorization": f"Bearer {token}"}
    is_error, text = await _call(client, h, "builder_list_groups", q="serw")
    assert not is_error, text
    [group] = json.loads(text)["items"]
    assert group["name"] == "Serwis" and group["id"]
    assert "builder_list_groups" in builder.tools_for(
        ResolvedAgentSpec(name="Bud", builder=["processes"])
    )
    is_error, text = await _call(client, h, "builder_get_schema", kind="process")
    assert not is_error, text
    assert "ack=true" in text and "split=true" in text and "input:odbiorcy" in text
