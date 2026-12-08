# SPDX-License-Identifier: LicenseRef-ABPM
"""Budowniczy: dziennik zdarzeń usługi wyzwalającej i ponowne przetworzenie."""

from __future__ import annotations

import asyncio
import json

from modules import builder, identity, mcp_gateway
from modules.agents import ResolvedAgentSpec
from modules.builder.tests.test_builder_resources import _call
from modules.triggers import TriggerEvent

TOOLS = ["builder_create_trigger", "builder_list_trigger_events", "builder_replay_trigger_events"]


async def _headers(container, client):
    await client.get("/api/agents")  # tworzy administratora
    async with container.db.sessionmaker() as s:
        uid = (await identity.resolve_principal(s)).user_id
        token = await mcp_gateway.issue(
            s, tools=[], builtins=TOOLS, run_id="run-te", agent_id="agent-te", user_id=uid
        )
        await s.commit()
    return {"Authorization": f"Bearer {token}"}


def test_processes_scope_has_trigger_event_tools():
    got = set(builder.tools_for(ResolvedAgentSpec(name="Bud", builder=["processes"])))
    assert {"builder_list_trigger_events", "builder_replay_trigger_events"} <= got


async def test_agent_reads_event_log_and_queues_replay(client, container):
    h = await _headers(container, client)
    err, text = await _call(
        client, h, "builder_create_trigger", name="Sklep", kind="webhook", event_name="bez_procesu"
    )
    assert not err, text
    svc_id = json.loads(text)["id"]
    r = await client.post(f"/api/trigger-services/{svc_id}/test-event", json={"payload": {"a": 1}})
    event_id = r.json()["event_id"]
    for _ in range(30):
        async with container.db.sessionmaker() as s:
            if (await s.get(TriggerEvent, event_id)).status != "pending":
                break
        await asyncio.sleep(0.05)
    err, text = await _call(client, h, "builder_list_trigger_events", id=svc_id)
    assert not err, text
    log = json.loads(text)
    assert log["total"] == 1 and log["items"][0]["status"] == "unmatched"
    assert "bez_procesu" in log["items"][0]["error"]
    err, text = await _call(client, h, "builder_list_trigger_events", id=svc_id, status=["done"])
    assert not err and json.loads(text)["total"] == 0
    err, text = await _call(client, h, "builder_replay_trigger_events", id=svc_id)
    assert not err and json.loads(text) == {"queued": 1}
    async with container.db.sessionmaker() as s:
        row = await s.get(TriggerEvent, event_id)
        assert row.status == "pending" and row.attempts == 0
    err, text = await _call(client, h, "builder_list_trigger_events", id="nie-ma")
    assert err
