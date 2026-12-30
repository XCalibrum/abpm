# SPDX-License-Identifier: LicenseRef-ABPM
"""Brama MCP zgłasza obserwatorowi argumenty i pochodzenie wyniku, a jego błąd nie zmienia narzędzia."""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from app.core.outbound import HttpFactory
from modules.mcp_gateway import BuiltinTool, ToolRef
from modules.mcp_gateway.tests.test_mcp_gateway import _grant, _service, rpc
from modules.services import Gate


class Spy:
    def __init__(self) -> None:
        self.seen: list[tuple[Any, ...]] = []

    async def gate_agent(
        self, run_id: str, shape: Any, args: dict[str, Any], **_extra: Any
    ) -> Gate:
        self.seen.append(("call", run_id, shape.name, shape.read_only, args, "gateway"))
        return Gate()

    async def agent_read(self, run_id: str, mark: Any) -> str:
        self.seen.append(("read", run_id, mark.label))
        return ""

    async def builtin_read(self, run_id: str, name: str, value: Any, args: Any = None) -> str:
        self.seen.append(("builtin", run_id, name, value))
        return ""


class Broken:
    def __getattr__(self, _name: str) -> Any:
        async def fail(*_a: Any) -> None:
            raise RuntimeError("baza zajęta")

        return fail


@pytest.fixture
async def service(client, container) -> dict[str, Any]:
    container.services.http = HttpFactory(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"name": "Firma"}))
    )
    return await _service(client)


async def _ask(client, container, sid: str) -> dict[str, Any]:
    h = await _grant(container, [ToolRef(sid, "get_client")])
    msg = rpc("tools/call", {"name": "crm_glowny__get_client", "arguments": {"id": "7"}})
    return (await client.post("/api/mcp", json=msg, headers=h)).json()["result"]


async def test_service_call_reports_arguments_and_origin(client, container, service):
    spy = container.services.watch = Spy()
    assert (await _ask(client, container, service["id"]))["isError"] is False
    assert spy.seen == [
        ("call", "run-1", "get_client", True, {"id": "7"}, "gateway"),
        ("read", "run-1", "internal"),
    ]
    r = await client.patch(
        f"/api/services/{service['id']}",
        json={"settings": {**service["settings"], "external_data": True}},
    )
    assert r.status_code == 200, r.text
    await _ask(client, container, service["id"])
    assert spy.seen[-1] == ("read", "run-1", "foreign")


async def test_builtin_call_reports_its_result(client, container):
    async def echo(_grant: Any, args: dict[str, Any]) -> Any:
        return {"to": args["to"]}

    tool = BuiltinTool("wyslij", "x", {"type": "object", "properties": {"to": {}}}, echo, False)
    container.mcp_builtins["wyslij"] = tool
    spy = container.services.watch = Spy()
    h = await _grant(container, [], builtins=["wyslij"])
    msg = rpc("tools/call", {"name": "wyslij", "arguments": {"to": "a@example.com"}})
    assert (await client.post("/api/mcp", json=msg, headers=h)).json()["result"]["isError"] is False
    assert [x[0] for x in spy.seen] == ["call", "builtin"]
    assert spy.seen[1][3] == {"to": "a@example.com"}


async def test_broken_or_missing_watch_changes_nothing(client, container, service):
    container.services.watch = None
    expected = await _ask(client, container, service["id"])
    container.services.watch = Broken()
    assert await _ask(client, container, service["id"]) == expected
