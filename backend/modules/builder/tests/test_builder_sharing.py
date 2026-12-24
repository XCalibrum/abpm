# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzia Budowniczego do udostępniania: publikacja po zależnościach i dostęp wskazanych osób."""

from __future__ import annotations

import json

from modules import identity, mcp_gateway
from modules.builder.tests.test_builder_resources import _call
from modules.builder.visibility import ACCESS_TOOL, SHARE_USERS_TOOL, VISIBILITY_TOOL


async def _grant(container, client):
    await client.get("/api/agents")  # tworzy administratora
    async with container.db.sessionmaker() as s:
        uid = (await identity.resolve_principal(s)).user_id
        token = await mcp_gateway.issue(
            s,
            tools=[],
            builtins=[VISIBILITY_TOOL, SHARE_USERS_TOOL, ACCESS_TOOL],
            run_id="run-sh",
            agent_id="agent-sh",
            user_id=uid,
        )
        await s.commit()
    return {"Authorization": f"Bearer {token}"}


async def test_publish_blocked_by_private_dependency_and_share_with_user(client, container):
    h = await _grant(container, client)
    know = (
        await client.post(
            "/api/knowledge", json={"kind": "text", "title": "Regulamin", "value": "x"}
        )
    ).json()
    skill = (
        await client.post(
            "/api/skills", json={"name": "Analiza", "instructions": "x", "knowledge": [know["id"]]}
        )
    ).json()
    err, text = await _call(
        client, h, VISIBILITY_TOOL, kind="skill", id=skill["id"], visibility="public"
    )
    assert err and "Regulamin" in text

    async with container.db.sessionmaker() as s:
        await identity.service.create_user(s, "ewa", "Ewa", ["configurator"])
        await s.commit()
    err, text = await _call(
        client, h, SHARE_USERS_TOOL, kind="skill", id=skill["id"], usernames=["ewa"]
    )
    assert not err, text
    assert json.loads(text)["users"] == ["ewa"]
    err, text = await _call(
        client, h, SHARE_USERS_TOOL, kind="skill", id=skill["id"], usernames=["nikt"]
    )
    assert err and "nikt" in text

    for kind, item in (("knowledge", know), ("skill", skill)):
        err, text = await _call(
            client, h, VISIBILITY_TOOL, kind=kind, id=item["id"], visibility="public"
        )
        assert not err, text


async def test_user_access_tool_lists_shared_items(client, container):
    h = await _grant(container, client)
    know = (
        await client.post(
            "/api/knowledge", json={"kind": "text", "title": "Regulamin", "value": "x"}
        )
    ).json()
    async with container.db.sessionmaker() as s:
        await identity.service.create_user(s, "ewa", "Ewa", ["configurator"])
        await s.commit()
    err, text = await _call(
        client, h, SHARE_USERS_TOOL, kind="knowledge", id=know["id"], usernames=["ewa"]
    )
    assert not err, text
    err, text = await _call(client, h, ACCESS_TOOL, username="ewa", kind="knowledge")
    assert not err, text
    body = json.loads(text)
    assert body["total"] == 1 and body["items"][0]["via"] == ["direct"]
    err, text = await _call(client, h, ACCESS_TOOL, username="nikt", kind="knowledge")
    assert err and "nikt" in text


async def test_folder_access_by_path(client, container):
    h = await _grant(container, client)
    await client.post("/api/folders", json={"name": "Kadry", "scope": "skills"})

    err, text = await _call(
        client,
        h,
        VISIBILITY_TOOL,
        kind="folder",
        scope="skills",
        path="Kadry",
        visibility="private",
    )

    assert not err, text
    items = (await client.get("/api/folders?scope=skills")).json()["items"]
    assert [f["visibility"] for f in items] == ["private"]
