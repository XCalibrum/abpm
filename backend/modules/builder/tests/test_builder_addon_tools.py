# SPDX-License-Identifier: LicenseRef-ABPM
"""Port narzędzi agentów z dodatku (atrapa ``notes``): kto je dostaje i co platforma robi przy każdym wywołaniu."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import select

from modules import agents, audit, builder, chat, identity, mcp_gateway, runtime
from modules.builder.service import GUIDE_SCOPES

CODE = """
from fastapi import APIRouter

ITEMS = {}

def create(host):
    router = APIRouter()

    async def read(call, args):
        return {"items": list(ITEMS), "user": call.actor.user_id, "foreign": call.foreign}

    async def make(call, args):
        ident = "n%d" % (len(ITEMS) + 1)
        ITEMS[ident] = args["name"]
        return {"id": ident, "name": args["name"], "foreign": call.foreign}

    async def change(call, args):
        ITEMS[args["id"]] = args["name"]
        return {"id": args["id"]}

    async def drop(call, args):
        del ITEMS[args["id"]]
        return {"deleted": True}

    async def boom(call, args):
        raise KeyError("x")

    name = {"type": "object", "properties": {"id": {"type": "string"}, "name": {"type": "string"}}}

    def tool(tool_name, run, effect=None):
        return {"name": tool_name, "description": tool_name, "input_schema": name, "run": run,
                "effect": effect, "link": "/addons/notes/{}"}

    router.agent_tools = {"scopes": ["pages"], "tools": [
        tool("list", read), tool("create", make, "create"), tool("save", change, "update"),
        tool("delete", drop, "delete"), tool("boom", boom)]}
    return router
"""

GUIDE_SPEC = agents.ResolvedAgentSpec(name="Przewodnik", builder=sorted(GUIDE_SCOPES))
NAMES = [f"builder_notes_{n}" for n in ("list", "create", "save", "delete", "boom")]


def package() -> bytes:
    data = {"id": "notes", "module": "notes_addon", "api_version": 1, "version": "1"}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("addon.json", json.dumps(data))
        z.writestr("python/notes_addon/__init__.py", CODE)
        z.writestr("web/index.js", "export const Page = () => null;")
    return out.getvalue()


@pytest.fixture
def data_dir(settings, tmp_path: Path):
    settings.data_dir = str(tmp_path)


def names_of(container, spec) -> list[str]:
    found = [n for provide in container.runs.builtin_providers for n in provide(spec)]
    return [n for n in found if n.startswith("builder_notes_")]


async def grant(container, *, taint: str = "own_data", conversation: bool = True) -> dict:
    """Przebieg agenta w trybie przewodnika i nagłówki z jego przepustką."""
    async with container.db.sessionmaker() as s:
        principal = await identity.resolve_principal(s)
        agent = await agents.create_agent(
            s, principal, GUIDE_SPEC.model_copy(update={"name": f"S{uuid4().hex[:8]}"})
        )
        conv_id = None
        if conversation:
            conv = chat.Conversation(agent_id=agent.id, title="R", owner_id=principal.user_id)
            s.add(conv)
            await s.flush()
            conv_id = conv.id
        run = runtime.AgentRun(
            agent_id=agent.id,
            agent_version=agent.version,
            conversation_id=conv_id,
            owner_id=principal.user_id,
            prompt="x",
            workdir="w",
            session_id=conv_id or "s",
            taint=taint,
        )
        s.add(run)
        await s.flush()
        token = await mcp_gateway.issue(
            s,
            tools=[],
            builtins=[*builder.tools_for(GUIDE_SPEC), *NAMES],
            run_id=run.id,
            agent_id=agent.id,
            user_id=principal.user_id,
        )
        await s.commit()
    return {"Authorization": f"Bearer {token}"}


async def call(client, head, tool, **arguments):
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": tool, "arguments": arguments},
    }
    result = (await client.post("/api/mcp", json=body, headers=head)).json()["result"]
    text = result["content"][0]["text"]
    return text if result["isError"] else json.loads(text)


async def test_only_builder_scopes_get_addon_tools(data_dir, client, container):
    assert names_of(container, GUIDE_SPEC) == []  # bez dodatku nic
    assert (await client.post("/api/addons/upload", content=package())).status_code == 200
    assert names_of(container, GUIDE_SPEC) == NAMES
    pages = agents.ResolvedAgentSpec(name="Strony", builder=["pages"])
    assert names_of(container, pages) == [n for n in NAMES if not n.endswith("delete")]
    other = agents.ResolvedAgentSpec(name="Skille", builder=["skills"])
    plain = agents.ResolvedAgentSpec(name="Zwykły")
    assert names_of(container, other) == [] and names_of(container, plain) == []

    head = await grant(container)
    listed = await client.post(
        "/api/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, headers=head
    )
    tools = {t["name"]: t for t in listed.json()["result"]["tools"]}
    assert tools["builder_notes_list"]["annotations"]["readOnlyHint"] is True
    assert tools["builder_notes_save"]["annotations"]["readOnlyHint"] is False


async def test_writes_are_audited_and_owned_by_the_conversation(data_dir, client, container):
    assert (await client.post("/api/addons/upload", content=package())).status_code == 200
    head = await grant(container)
    made = await call(client, head, "builder_notes_create", name="Salon")
    assert (made["id"], made["foreign"]) == ("n1", False)
    session = await call(client, head, "builder_session_list")
    assert [(i["type"], i["id"], i["title"], i["link"]) for i in session["items"]] == [
        ("addon:notes", "n1", "Salon", "/addons/notes/n1")
    ]
    await call(client, head, "builder_notes_save", id="n1", name="Kuchnia")

    # inna rozmowa nie zmienia i nie usuwa, a bez rozmowy nie usuwa się wcale
    stranger = await grant(container)
    for tool in ("builder_notes_save", "builder_notes_delete"):
        refused = await call(client, stranger, tool, id="n1", name="X")
        assert "nie powstał w tej rozmowie" in refused
    alone = await grant(container, conversation=False)
    assert "tylko w rozmowie" in await call(client, alone, "builder_notes_delete", id="n1")

    assert (await call(client, head, "builder_notes_delete", id="n1"))["deleted"] is True
    assert (await call(client, head, "builder_session_list"))["items"] == []

    async with container.db.sessionmaker() as s:
        rows = list(await s.scalars(select(audit.AuditLog).where(audit.AuditLog.target_id == "n1")))
    assert sorted(r.action for r in rows) == [
        "builder.notes.create",
        "builder.notes.delete",
        "builder.notes.update",
    ]
    assert {r.actor_type for r in rows} == {"agent"} and rows[0].data["addon"] == "notes"


async def test_addon_learns_about_foreign_data_and_errors_stay_inside(data_dir, client, container):
    assert (await client.post("/api/addons/upload", content=package())).status_code == 200
    head = await grant(container, taint="foreign")
    assert (await call(client, head, "builder_notes_list"))["foreign"] is True
    assert "nie zadziałało" in await call(client, head, "builder_notes_boom")
