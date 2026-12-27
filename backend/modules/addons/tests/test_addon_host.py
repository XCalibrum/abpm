# SPDX-License-Identifier: LicenseRef-ABPM
"""Platforma pod dodatki z własnymi elementami (Pilot): udostępnianie, procesy i narzędzia MCP jako użytkownik."""

from __future__ import annotations

import io
import json
import sys
import zipfile
from pathlib import Path

import pytest
from sqlalchemy import select

from app.core.errors import Forbidden, NotFound
from modules import audit, identity, mcp_gateway
from modules.addons.host import Host
from modules.identity import Permission, Principal

CODE = """
from fastapi import APIRouter

ITEMS = {}

def create(host):
    router = APIRouter()
    ITEMS["r1"] = {"owner_id": "owner-1", "name": "Salon", "visibility": "private"}

    async def get(item_id):
        return ITEMS.get(item_id)

    async def set_visibility(item_id, value):
        ITEMS[item_id]["visibility"] = value

    async def find(prefix):
        return [i for i in ITEMS if i.startswith(prefix)]

    ITEMS["0a1b2c3d-0000-4000-8000-000000000001"] = {"owner_id": "owner-1", "name": "Kuchnia", "visibility": "private"}
    router.share_kinds = {
        "item": {"label": "element", "get": get, "set_visibility": set_visibility, "find": find}
    }

    @router.get("/item")
    async def item():
        return ITEMS["r1"]

    return router
"""


def package() -> bytes:
    data = {"id": "shelf", "module": "shelf_addon", "api_version": 1, "version": "1"}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("addon.json", json.dumps(data))
        z.writestr("python/shelf_addon/__init__.py", CODE)
        z.writestr("web/index.js", "export const Page = () => null;")
    return out.getvalue()


@pytest.fixture
def data_dir(settings, tmp_path: Path):
    settings.data_dir = str(tmp_path)
    return tmp_path


def person(user_id: str, *perms: Permission, shared: tuple[str, ...] = ()) -> Principal:
    return Principal(
        user_id=user_id,
        username=user_id,
        display_name=user_id,
        permissions=frozenset(p.value for p in perms),
        shared_ids=frozenset(shared),
    )


async def test_addon_item_is_shared_with_the_platform_dialog(data_dir, client, container):
    assert (await client.post("/api/addons/upload", content=package())).status_code == 200
    base = "/api/sharing/x.shelf.item/r1"
    async with container.db.sessionmaker() as s:
        other = identity.User(username="ala", display_name="Ala")
        s.add(other)
        await s.commit()

    info = (await client.get(base)).json()
    assert (info["name"], info["visibility"], info["dependencies"]) == ("Salon", "private", [])

    shared = await client.put(f"{base}/users", json={"user_ids": [other.id]})
    assert [u["id"] for u in shared.json()["users"]] == [other.id]
    async with container.db.sessionmaker() as s:
        principal = await identity.principal_for(s, await s.get(identity.User, other.id))
    host = Host("shelf", data_dir, lambda: container)
    assert host.can_view(principal, "r1", "owner-1", "private")
    assert not host.can_view(principal, "r2", "owner-1", "private")
    assert not host.can_edit(principal, "owner-1")

    public = await client.put(f"{base}/visibility", json={"visibility": "public"})
    assert public.json()["visibility"] == "public"
    assert (await client.get("/api/x/shelf/item")).json()["visibility"] == "public"

    named = (await client.get("/api/links/x.shelf.item/0a1b2c3d")).json()
    assert (named["name"], named["short"]) == ("Kuchnia", "0a1b2c3d")
    assert (await client.get("/api/links/x.shelf.item/ffffffff")).status_code == 404
    assert (await client.get("/api/links/x.none.item/0a1b2c3d")).status_code == 404
    assert (await client.get("/api/sharing/x.shelf.item/missing")).status_code == 404
    assert (await client.get("/api/sharing/x.shelf.other/r1")).status_code == 404
    assert (await client.get("/api/sharing/x.none.item/r1")).status_code == 404


async def test_mcp_tool_call_needs_access_and_permission_and_is_audited(
    data_dir, container, monkeypatch
):
    calls: list[tuple[str, dict[str, object]]] = []

    async def fake_call(server, name, arguments, *, gateway):
        calls.append((name, arguments))
        return "gotowe"

    monkeypatch.setattr(mcp_gateway, "call_tool", fake_call)
    host = Host("shelf", data_dir, lambda: container)
    admin = Principal(
        user_id="admin", username="admin", display_name="admin", permissions=frozenset({"*"})
    )
    async with container.db.sessionmaker() as s:
        s.add(identity.User(id="admin", username="szef", display_name="Szef"))
        await s.flush()
        server = await mcp_gateway.create_server(
            s, admin, name="Światło", transport="stdio", command=sys.executable
        )
        server.tools = [{"name": "switch", "description": "", "input_schema": {}}]
        await s.commit()
        runner = person("jan", Permission.PROCESS_RUN, Permission.MCP_VIEW)

        with pytest.raises(NotFound):  # cudzy prywatny serwer
            await host.call_mcp_tool(s, runner, server.id, "switch", {})
        assert await host.mcp_tools(s, runner, server.id) is None

        shared = person("jan", Permission.PROCESS_RUN, shared=(server.id,))
        with pytest.raises(NotFound):
            await host.call_mcp_tool(s, shared, server.id, "nope", {})
        with pytest.raises(Forbidden):
            await host.call_mcp_tool(s, person("ola", shared=(server.id,)), server.id, "switch", {})
        assert calls == []

        out = await host.call_mcp_tool(
            s, shared, server.id, "switch", {"on": True, "password": "tajne-haslo"}
        )
        assert out == "gotowe" and calls == [("switch", {"on": True, "password": "tajne-haslo"})]

    async with container.db.sessionmaker() as s:
        entry = (
            await s.execute(
                select(audit.AuditLog).where(audit.AuditLog.action == "mcp_server.call")
            )
        ).scalar_one()
    assert entry.actor_id == "jan" and entry.outcome == "success"
    assert entry.data["tool"] == "switch" and "tajne-haslo" not in entry.data["args"]
