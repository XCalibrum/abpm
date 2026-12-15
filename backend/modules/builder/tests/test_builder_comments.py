# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzia Budowniczego do komentarzy: odczyt i dodanie w imieniu użytkownika."""

from __future__ import annotations

import json

from modules import identity, mcp_gateway
from modules.builder.comments_tools import ADD_COMMENT_TOOL, LIST_COMMENTS_TOOL
from modules.builder.tests.test_builder_resources import _call


async def test_agent_adds_and_lists_comments(client, container):
    await client.get("/api/agents")  # tworzy administratora
    async with container.db.sessionmaker() as s:
        uid = (await identity.resolve_principal(s)).user_id
        token = await mcp_gateway.issue(
            s,
            tools=[],
            builtins=[ADD_COMMENT_TOOL, LIST_COMMENTS_TOOL],
            run_id="run-c",
            agent_id="agent-c",
            user_id=uid,
        )
        await s.commit()
    h = {"Authorization": f"Bearer {token}"}
    know = (
        await client.post(
            "/api/knowledge", json={"kind": "text", "title": "Regulamin", "value": "x"}
        )
    ).json()
    err, text = await _call(
        client,
        h,
        ADD_COMMENT_TOOL,
        kind="knowledge",
        id=know["id"],
        body="<p>Do poprawy <script>x</script></p>",
    )
    assert not err, text
    assert json.loads(text)["body"] == "<p>Do poprawy </p>"
    err, text = await _call(client, h, LIST_COMMENTS_TOOL, kind="knowledge", id=know["id"])
    assert not err and len(json.loads(text)["comments"]) == 1
    err, _ = await _call(client, h, ADD_COMMENT_TOOL, kind="knowledge", id=know["id"], body="<br>")
    assert err
