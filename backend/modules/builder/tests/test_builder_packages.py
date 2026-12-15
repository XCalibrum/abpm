# SPDX-License-Identifier: LicenseRef-ABPM
"""Budowniczy: zakresy „guides” i „packages” (przewodniki i paczki współdzielenia)."""

from __future__ import annotations

import json

from modules import builder, identity, mcp_gateway
from modules.agents import ResolvedAgentSpec
from modules.builder.guides import GUIDE_TOOLS
from modules.builder.packages import PACKAGE_TOOLS
from modules.builder.tests.test_builder_resources import _call


def _tools(*scopes):
    return set(builder.tools_for(ResolvedAgentSpec(name="Bud", builder=list(scopes))))


def test_guides_scope_gives_only_guide_tools_and_packages_scope_package_tools():
    assert set(GUIDE_TOOLS) <= _tools("guides")
    assert not set(PACKAGE_TOOLS) & _tools("guides")
    assert set(PACKAGE_TOOLS) <= _tools("packages")
    assert not set(GUIDE_TOOLS) & _tools("packages")
    assert not builder.is_guide(ResolvedAgentSpec(name="Bud", builder=["guides", "packages"]))


async def test_agent_builds_package_from_listed_items(client, container):
    await client.get("/api/agents")
    async with container.db.sessionmaker() as s:
        uid = (await identity.resolve_principal(s)).user_id
        token = await mcp_gateway.issue(
            s,
            tools=[],
            builtins=[*PACKAGE_TOOLS, "builder_create_agent"],
            run_id="run-p",
            agent_id="agent-p",
            user_id=uid,
        )
        await s.commit()
    h = {"Authorization": f"Bearer {token}"}
    err, text = await _call(
        client,
        h,
        "builder_create_agent",
        spec={"name": "Do paczki", "role": "Analityk", "avatar": {"color": "teal", "variant": 2}},
    )
    assert not err, text
    err, text = await _call(client, h, "builder_list_package_items", kind="agent", q="Do paczki")
    assert not err, text
    found = json.loads(text)["items"]
    assert [i["name"] for i in found] == ["Do paczki"]
    err, text = await _call(
        client,
        h,
        "builder_create_package",
        name="Moja paczka",
        items=[{"kind": "agent", "id": found[0]["id"]}],
    )
    assert not err, text
    made = json.loads(text)
    assert made["items"][0]["kind"] == "agent" and made["link"].startswith("/config/sharing/")
    err, text = await _call(client, h, "builder_list_packages")
    assert not err and [p["name"] for p in json.loads(text)["items"]] == ["Moja paczka"]
    err, text = await _call(client, h, "builder_create_package", name="Pusta", items=[])
    assert err
