# SPDX-License-Identifier: LicenseRef-ABPM
"""Budowniczy: usługa publikująca do tematu Kafki (broker, operacja kafka)."""

from __future__ import annotations

import json

from modules import identity, mcp_gateway
from modules.builder.tests.test_builder_resources import _call

TOOLS = ["builder_create_service", "builder_add_operation"]


async def _headers(container, client):
    await client.get("/api/agents")  # tworzy administratora
    async with container.db.sessionmaker() as s:
        uid = (await identity.resolve_principal(s)).user_id
        token = await mcp_gateway.issue(
            s, tools=[], builtins=TOOLS, run_id="run-bs", agent_id="agent-bs", user_id=uid
        )
        await s.commit()
    return {"Authorization": f"Bearer {token}"}


async def test_agent_creates_kafka_service_with_publish_operation(client, container):
    h = await _headers(container, client)
    op = {"title": "Wyślij", "protocol": "kafka", "broker": {"topic": "orders"}}
    err, text = await _call(
        client,
        h,
        "builder_create_service",
        name="Kafka zamówień",
        base_url="k1:9092",
        broker={"kind": "kafka"},
        operations={"send_order": op},
    )
    assert not err, text
    out = json.loads(text)
    assert out["base_url"] == "kafka://k1:9092" and out["operations"] == ["send_order"]
    rest = {"title": "Lista", "method": "GET", "path": "/x"}
    err, text = await _call(
        client, h, "builder_add_operation", service_id=out["id"], name="lista", operation=rest
    )
    assert err and "brokera" in text
