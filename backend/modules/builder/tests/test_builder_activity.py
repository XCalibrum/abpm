# SPDX-License-Identifier: LicenseRef-ABPM
"""Budowniczy: dziennik zadań AI w rozmowie (tylko odczyt)."""

from __future__ import annotations

import json

from modules import builder, identity, mcp_gateway
from modules.agents import ResolvedAgentSpec
from modules.builder.activity import ACTIVITY_TOOLS
from modules.builder.tests.test_builder_resources import _call
from modules.runtime import AiCall


def test_processes_scope_has_activity_tool():
    got = set(builder.tools_for(ResolvedAgentSpec(name="Bud", builder=["processes"])))
    assert set(ACTIVITY_TOOLS) <= got


async def test_agent_lists_recent_ai_activity(client, container):
    await client.get("/api/agents")
    async with container.db.sessionmaker() as s:
        uid = (await identity.resolve_principal(s)).user_id
        s.add(
            AiCall(
                kind="text_assist",
                owner_id=uid,
                status="succeeded",
                runtime="claude-cli",
                duration_ms=500,
            )
        )
        s.add(
            AiCall(
                kind="process_ai", owner_id=uid, status="failed", context_ref="r1", duration_ms=900
            )
        )
        token = await mcp_gateway.issue(
            s,
            tools=[],
            builtins=list(ACTIVITY_TOOLS),
            run_id="run-a",
            agent_id="agent-a",
            user_id=uid,
        )
        await s.commit()
    h = {"Authorization": f"Bearer {token}"}
    err, text = await _call(client, h, "builder_list_ai_activity", status="failed")
    assert not err
    out = json.loads(text)
    assert [i["kind"] for i in out["items"]] == ["process_ai"]
    assert out["items"][0]["link"] == "/runs/r1" and out["view"] == "/log"


async def test_agent_reads_version_and_license(client, container):
    from app.version import VERSION

    await client.get("/api/agents")
    async with container.db.sessionmaker() as s:
        uid = (await identity.resolve_principal(s)).user_id
        token = await mcp_gateway.issue(
            s,
            tools=[],
            builtins=["builder_get_about"],
            run_id="run-b",
            agent_id="agent-b",
            user_id=uid,
        )
        await s.commit()
    h = {"Authorization": f"Bearer {token}"}
    err, text = await _call(client, h, "builder_get_about")
    assert not err and VERSION in text and "Calibrum" in text
    public = (await client.get("/api/about")).json()
    assert public["version"] == VERSION and public["license"] == "LicenseRef-ABPM"


async def test_agent_reads_token_limits(client, container):
    await client.get("/api/agents")
    await client.put("/api/limits", json={"scope": "user", "period": "day", "max_tokens": 900})
    async with container.db.sessionmaker() as s:
        uid = (await identity.resolve_principal(s)).user_id
        token = await mcp_gateway.issue(
            s,
            tools=[],
            builtins=["builder_token_limits"],
            run_id="run-l",
            agent_id="agent-l",
            user_id=uid,
        )
        await s.commit()
    err, text = await _call(client, {"Authorization": f"Bearer {token}"}, "builder_token_limits")
    assert not err
    out = json.loads(text)
    assert out["enabled"] is True and out["mine"][0]["limit"] == 900
    assert out["view"] == "/account/settings"


async def test_agent_reads_ui_languages(client, container):
    await client.put("/api/translations/pl/common.save", json={"value": "Zachowaj"})
    await client.get("/api/agents")
    async with container.db.sessionmaker() as s:
        uid = (await identity.resolve_principal(s)).user_id
        token = await mcp_gateway.issue(
            s,
            tools=[],
            builtins=list(ACTIVITY_TOOLS),
            run_id="run-l",
            agent_id="agent-l",
            user_id=uid,
        )
        await s.commit()
    h = {"Authorization": f"Bearer {token}"}
    err, text = await _call(client, h, "builder_ui_languages")
    assert not err
    out = json.loads(text)
    assert [x["code"] for x in out["languages"]] == ["pl", "en"] and out["edited_texts"] == {
        "pl": 1
    }
    await client.put("/api/translations/fields/en?ref=agent:a1:name", json={"value": "Assistant"})
    err, text = await _call(client, h, "builder_ui_languages", field_ref="agent:a1:name")
    assert not err
    assert json.loads(text)["field_values"] == {"en": "Assistant"}


async def test_admin_agent_reads_ai_usage(client, container):
    from modules.runtime import AiUsage

    await client.get("/api/agents")
    async with container.db.sessionmaker() as s:
        uid = (await identity.resolve_principal(s)).user_id
        for agent, tokens, cost in (("a-1", 100, 0.5), ("a-2", 900, 0.1)):
            s.add(
                AiUsage(
                    source="chat",
                    kind="chat",
                    status="succeeded",
                    owner_id=uid,
                    agent_id=agent,
                    input_tokens=tokens,
                    output_tokens=0,
                    cache_read_tokens=0,
                    cache_write_tokens=0,
                    tokens=tokens,
                    cost_usd=cost,
                    duration_ms=10,
                )
            )
        token = await mcp_gateway.issue(
            s,
            tools=[],
            builtins=["builder_ai_usage"],
            run_id="run-u",
            agent_id="agent-u",
            user_id=uid,
        )
        await s.commit()
    h = {"Authorization": f"Bearer {token}"}
    err, text = await _call(client, h, "builder_ai_usage", sort="tokens")
    assert not err
    out = json.loads(text)
    assert out["total"]["calls"] == 2 and out["total"]["units_total"] == 1000
    assert out["total"]["cost_usd"] == 0.6 and out["view"] == "/usage"
    assert [g["id"] for g in out["groups"]] == ["a-2", "a-1"]
