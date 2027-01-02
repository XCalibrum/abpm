# SPDX-License-Identifier: LicenseRef-ABPM
"""Serwer MCP dodatku w bramie XBPM: przypięcie do przebiegu, prawa człowieka, łańcuch uruchomień i bariery."""

from __future__ import annotations

import io
import json
import sys
import zipfile
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select

from app.core.errors import Forbidden
from modules import agents, audit, identity, library, mcp_gateway, runtime
from modules import settings as app_settings
from modules.addons.deps import addons_of
from modules.runtime.cli import ClaudeCliRuntime

FAKE_CLI = Path(runtime.__file__).parent / "tests" / "fake_claude.py"

CODE = """
ITEMS = {"i1": {"key": "v1", "agent": "", "owner": ""}}

def create(host):
    from fastapi import APIRouter

    router = APIRouter()

    def tool(name, read_only, key):
        return {"name": name, "description": "Opis " + name, "read_only": read_only, "key": key}

    def all_tools(item):
        return [tool("go", False, item["key"]), tool("info", True, "")]

    async def catalog(item_id):
        item = ITEMS.get(item_id)
        return None if item is None else all_tools(item)

    async def tools(s, actor, item_id):
        item = ITEMS.get(item_id)
        if item is None or actor.user_id != item["owner"]:
            return []
        return all_tools(item)

    async def call(context, item_id, name, args):
        if name == "info":
            return {"items": 1}
        run_id = await host.run_agent(context.session, context.actor, ITEMS[item_id]["agent"], "Zrób to")
        return {"agent_run_id": run_id}

    router.mcp_servers = {"catalog": catalog, "tools": tools, "call": call}
    return router
"""


def package() -> bytes:
    data = {"id": "panel", "module": "panel_addon", "api_version": 1, "version": "1"}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("addon.json", json.dumps(data))
        z.writestr("python/panel_addon/__init__.py", CODE)
        z.writestr("web/index.js", "export const Page = () => null;")
    return out.getvalue()


class World:
    def __init__(self, client: Any, container: Any) -> None:
        self.client, self.container = client, container

    async def setup(self, data_dir: Path) -> None:
        assert (await self.client.post("/api/addons/upload", content=package())).status_code == 200
        self.container.runs.runtime = ClaudeCliRuntime([sys.executable, str(FAKE_CLI)])
        app = self.client._transport.app
        self.addons = addons_of(app.state)
        self.host = self.addons.load("panel").host
        self.items = sys.modules["panel_addon"].ITEMS
        async with self.container.db.sessionmaker() as s:
            user = await identity.service.create_user(s, "ola", "Ola", ["administrator"])
            other = await identity.service.create_user(s, "jan", "Jan", ["administrator"])
            await s.commit()
            self.user_id, self.other_id = user.id, other.id
            self.principal = await identity.principal_for(s, user)
        self.items["i1"]["owner"] = self.user_id
        async with self.container.db.sessionmaker() as s:
            self.server_id = await self.host.save_agent_server(
                s, self.principal, server_id=None, name="Panel: Salon", item_id="i1"
            )
            await s.commit()
        skill = await self.client.post(
            "/api/skills", json={"name": "Panel", "mcp_servers": [self.server_id]}
        )
        assert skill.status_code == 201, skill.text
        agent = await self.client.post("/api/agents", json={"name": "Operator"})
        assert agent.status_code == 201, agent.text
        self.agent_id = agent.json()["id"]
        spec = agent.json()["spec"]
        saved = await self.client.put(
            f"/api/agents/{self.agent_id}", json={**spec, "skills": [skill.json()["id"]]}
        )
        assert saved.status_code == 200, saved.text
        self.items["i1"]["agent"] = self.agent_id

    async def prepare(self, **fields: Any) -> tuple[dict[str, str], Any]:
        """Przebieg bez uruchamiania CLI: nagłówki z jego przepustką i specyfikacja."""
        async with self.container.db.sessionmaker() as s:
            agent = await agents.get(s, self.agent_id)
            run = runtime.AgentRun(
                agent_id=agent.id,
                agent_version=agent.version,
                prompt="p",
                session_id="s",
                workdir="w",
                **{"owner_id": self.user_id, **fields},
            )
            s.add(run)
            await s.commit()
            spec, _, _ = await self.container.runs._prepare(s, run)
            await s.commit()
        config = json.loads(spec.mcp_config_file.read_text(encoding="utf-8"))
        return config["mcpServers"]["abpm"]["headers"], spec

    async def rpc(self, head: dict[str, str], method: str, **params: Any) -> dict[str, Any]:
        body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        return (await self.client.post("/api/mcp", json=body, headers=head)).json()

    async def names(self, head: dict[str, str]) -> list[str]:
        reply = await self.rpc(head, "tools/list")
        return [t["name"] for t in reply["result"]["tools"] if t["name"].startswith("panel")]

    async def press(self, head: dict[str, str]) -> tuple[bool, str]:
        reply = await self.rpc(head, "tools/call", name="panel_salon__go", arguments={})
        if "error" in reply:
            return False, reply["error"]["message"]
        result = reply["result"]
        text = result["content"][0]["text"]
        if not result["isError"]:
            await self.container.runs.wait(json.loads(text)["agent_run_id"])
        return not result["isError"], text


@pytest.fixture
def data_dir(settings: Any, tmp_path: Path) -> Path:
    settings.data_dir = str(tmp_path)
    return tmp_path


@pytest.fixture
async def world(data_dir: Path, client: Any, container: Any) -> World:
    made = World(client, container)
    await made.setup(data_dir)
    return made


async def test_server_is_an_ordinary_server_that_only_the_addon_manages(world: World) -> None:
    listed = (await world.client.get("/api/mcp/servers")).json()["items"]
    server = next(x for x in listed if x["id"] == world.server_id)
    assert (server["transport"], [t["name"] for t in server["tools"]]) == ("addon", ["go", "info"])
    for body in (
        {"name": "x2", "transport": "addon"},
        {"name": "x2", "transport": "stdio", "command": "python"},
    ):
        refused = await world.client.put(f"/api/mcp/servers/{world.server_id}", json=body)
        assert refused.status_code == 409, refused.text
    created = await world.client.post("/api/mcp/servers", json={"name": "x2", "transport": "addon"})
    assert created.status_code == 422
    async with world.container.db.sessionmaker() as s:
        row = await mcp_gateway.get_server(s, world.server_id)
        with pytest.raises(mcp_gateway.McpClientError):
            await mcp_gateway.call_tool(row, "go", {}, gateway=world.container.services)
        with pytest.raises(mcp_gateway.McpClientError):
            await mcp_gateway.client_config(row, gateway=world.container.services)
        assert await world.host.mcp_tools(s, world.principal, world.server_id) is None
        assert (await world.host.mcp_servers(s, world.principal))["items"] == []
        usage = await world.host.mcp_server_usage(s, world.principal, world.server_id)
    assert [k["name"] for k in usage["skills"]] == ["Panel"]
    assert [a["name"] for a in usage["agents"]] == ["Operator"]
    exported = await world.client.get("/api/mcp/servers/export")
    assert "Panel: Salon" not in exported.text


async def test_needs_permission_to_publish(world: World) -> None:
    viewer = identity.Principal(
        user_id=world.user_id, username="ola", display_name="Ola", permissions=frozenset()
    )
    async with world.container.db.sessionmaker() as s:
        with pytest.raises(Forbidden):
            await world.host.save_agent_server(s, viewer, server_id=None, name="Inny", item_id="i1")


async def test_tools_follow_the_person_the_run_works_for(world: World) -> None:
    head, spec = await world.prepare()
    assert await world.names(head) == ["panel_salon__go", "panel_salon__info"]
    assert "mcp__abpm__panel_salon__go" in spec.allowed_tools
    other, _ = await world.prepare(owner_id=world.other_id)
    assert "panel" not in json.dumps(await world.rpc(other, "tools/list"))


async def test_press_runs_as_that_person_with_a_depth_and_audit(world: World) -> None:
    head, _ = await world.prepare()
    ok, text = await world.press(head)
    assert ok, text
    child_id = json.loads(text)["agent_run_id"]
    async with world.container.db.sessionmaker() as s:
        child = await s.get(runtime.AgentRun, child_id)
        assert (child.owner_id, child.depth, child.parent_run_id) == (world.user_id, 1, None)
        rows = list(
            await s.scalars(
                select(audit.AuditLog).where(audit.AuditLog.action == "mcp_server.addon_call")
            )
        )
    assert [(r.actor_type, r.data["on_behalf_of"]) for r in rows] == [("agent", world.user_id)]


async def test_chain_of_presses_stops(world: World) -> None:
    async with world.container.db.sessionmaker() as s:
        limit = int(await app_settings.get_value(s, app_settings.MAX_DELEGATION_DEPTH))
    head, _ = await world.prepare(depth=limit)
    ok, text = await world.press(head)
    assert not ok and "głębokość" in text


async def test_chain_is_counted_through_processes(world: World) -> None:
    from modules import engine
    from modules.addons.agent_servers import chain_depth

    async with world.container.db.sessionmaker() as s:
        run = engine.ProcessRun(
            owner_id=world.user_id,
            process_version=1,
            name="P",
            spec={},
            current_step="a",
            input="",
            summary="",
            state={"source": {"kind": "manual", "label": "x", "depth": 2}},
        )
        s.add(run)
        await s.flush()
        step = runtime.AgentRun(kind="process", context_ref=run.id, depth=0, id="step-run")
        assert await chain_depth(s, step) == 2
        await s.rollback()


async def test_a_press_has_a_limit_per_run(world: World, monkeypatch: Any) -> None:
    from modules.addons import agent_servers

    monkeypatch.setattr(agent_servers, "MAX_PER_RUN", 1)
    head, _ = await world.prepare()
    assert (await world.press(head))[0]
    ok, text = await world.press(head)
    assert not ok and "Zbyt wiele" in text


async def test_a_changed_button_is_not_run_in_a_started_run(world: World) -> None:
    head, _ = await world.prepare()
    world.items["i1"]["key"] = "v2"
    assert await world.names(head) == ["panel_salon__info"]
    ok, _text = await world.press(head)
    assert not ok
    fresh, _ = await world.prepare()
    assert "panel_salon__go" in await world.names(fresh)


async def test_switched_off_addon_blocks_the_server(world: World) -> None:
    head, _ = await world.prepare()
    assert (await world.client.post("/api/addons/panel/disable")).status_code == 200
    assert await world.names(head) == []
    async with world.container.db.sessionmaker() as s:
        row = await mcp_gateway.get_server(s, world.server_id)
        assert world.addons.blocked_server(row)


async def test_removing_the_addon_removes_its_servers(world: World) -> None:
    assert (await world.client.delete("/api/addons/panel")).status_code == 204
    listed = (await world.client.get("/api/mcp/servers")).json()["items"]
    assert [x for x in listed if x["id"] == world.server_id] == []


async def test_outside_data_in_blocking_mode_stops_presses(world: World, monkeypatch: Any) -> None:
    async def blocking(*_: Any) -> bool:
        return True

    head, _ = await world.prepare(taint="foreign")
    monkeypatch.setattr(world.container.services.watch, "blocking", blocking)
    ok, text = await world.press(head)
    assert not ok and "spoza firmy" in text


async def test_a_person_without_an_account_gets_nothing(world: World) -> None:
    head, _ = await world.prepare()
    async with world.container.db.sessionmaker() as s:
        user = await s.get(identity.User, world.user_id)
        user.is_active = False
        await s.commit()
    assert await world.names(head) == []


async def test_files_saved_by_the_addon_land_in_the_library(world: World) -> None:
    async def call(context: Any, item_id: str, name: str, args: dict[str, Any]) -> dict[str, Any]:
        ref = await world.host.save_file(
            context.session, context.actor, "obraz.png", b"png", "image/png"
        )
        await context.session.commit()
        return {"file": ref["id"]}

    world.addons.load("panel").router.mcp_servers["call"] = call
    head, _ = await world.prepare()
    reply = await world.rpc(head, "tools/call", name="panel_salon__info", arguments={})
    assert not reply["result"]["isError"], reply
    async with world.container.db.sessionmaker() as s:
        rows = list(await s.scalars(select(library.LibraryFile)))
    assert [(f.name, f.agent_name, f.owner_id) for f in rows] == [
        ("obraz.png", "Operator", world.user_id)
    ]
