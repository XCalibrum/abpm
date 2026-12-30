# SPDX-License-Identifier: LicenseRef-ABPM
"""Pliki w dodatkach (``Host.read_file``, ``save_file``) i wspólny serwer MCP dodatku z samymi narzędziami."""

from __future__ import annotations

import io
import json
import sys
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from app.core.errors import NotFound
from modules import files, identity, runtime
from modules.addons.deps import addons_of

CODE = """
def create(host):
    from pathlib import Path

    from fastapi import APIRouter

    router = APIRouter()

    async def catalog(item_id):
        return [{"name": "read", "description": "Czyta", "read_only": True, "key": "1"}]

    async def tools(s, actor, item_id):
        return await catalog(item_id)

    async def call(context, item_id, name, args):
        return {}

    router.mcp_servers = {"catalog": catalog, "tools": tools, "call": call}
    router.agent_server = "Biuro"
    router.local_commands = [
        {"id": "hello", "name": "Powitanie", "executable": host.python, "args": [str(Path(__file__))]}
    ]
    return router
"""


def package() -> bytes:
    data = {"id": "office", "module": "office_files_test", "api_version": 1, "version": "1"}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("addon.json", json.dumps(data))
        z.writestr("python/office_files_test/__init__.py", CODE)
    return out.getvalue()


@pytest.fixture(autouse=True)
def fresh_module() -> Iterator[None]:
    """Każdy test ma własny katalog, a moduł dodatku nazywa się tak samo."""
    yield
    sys.modules.pop("office_files_test", None)
    sys.path[:] = [p for p in sys.path if Path(p).parent.name != "office"]


async def install(client: Any) -> Any:
    assert (await client.post("/api/addons/upload", content=package())).status_code == 200
    return addons_of(client._transport.app.state).load("office").host


async def test_install_creates_one_shared_server(client: Any) -> None:
    await install(client)
    await install(client)  # aktualizacja nie dokłada drugiego
    servers = (await client.get("/api/mcp/servers")).json()
    rows = servers["items"] if isinstance(servers, dict) else servers
    assert [r["name"] for r in rows] == ["Biuro"]
    assert rows[0]["visibility"] == "public"

    assert (await client.delete("/api/addons/office")).status_code == 204
    after = (await client.get("/api/mcp/servers")).json()
    assert not (after["items"] if isinstance(after, dict) else after)


async def test_files_follow_the_person(client: Any, container: Any, tmp_path: Path) -> None:
    host = await install(client)
    async with container.db.sessionmaker() as s:
        ola = await identity.service.create_user(s, "ola", "Ola", ["executor"])
        jan = await identity.service.create_user(s, "jan", "Jan", ["executor"])
        await s.commit()
        me = await identity.principal_for(s, ola)
        other = await identity.principal_for(s, jan)
        saved = await host.save_file(s, me, "../a.txt", b"abc", "text/plain")
        await s.commit()
        assert saved["name"] == "a.txt"
        read = await host.read_file(s, me, {"$file": saved})
        assert read["data"] == b"abc" and read["created_by"] == me.user_id
        with pytest.raises(NotFound):
            await host.read_file(s, other, saved["id"])

        agent = (await client.post("/api/agents", json={"name": "Operator"})).json()
        run = runtime.AgentRun(
            agent_id=agent["id"],
            agent_version=1,
            prompt="p",
            session_id="s",
            workdir="w-files",
            owner_id=me.user_id,
        )
        s.add(run)
        await s.commit()
        home = container.runs.runs_dir / "w-files"
        (home / "attachments").mkdir(parents=True)
        (home / "attachments" / "n.txt").write_bytes(b"x")
        (home / "secret.txt").write_bytes(b"no")
        found = await host.read_file(s, me, "attachments/n.txt", run.id)
        assert found["data"] == b"x" and found["id"] == ""
        for bad in ("attachments/../secret.txt", "attachments/none.txt"):
            with pytest.raises(NotFound):
                await host.read_file(s, me, bad, run.id)
        with pytest.raises(NotFound):
            await host.read_file(s, other, "attachments/n.txt", run.id)

        # plik z wyzwalacza czytelny tylko przez przebieg procesu, który go niesie
        hook = await files.save(s, b"z", "z.txt", "text/plain", created_by="trigger:1")
        await s.commit()
        with pytest.raises(NotFound):
            await host.read_file(s, me, hook.id, run.id)


async def test_local_commands_follow_the_addon(client: Any, container: Any) -> None:
    await install(client)

    async def commands() -> dict[str, bool]:
        items = (await client.get("/api/local-commands")).json()
        rows = items["items"] if isinstance(items, dict) else items
        return {r["id"]: r["enabled"] for r in rows}

    assert await commands() == {"office_hello": True}
    await install(client)
    assert await commands() == {"office_hello": True}
    assert (await client.post("/api/addons/office/disable")).status_code == 200
    assert await commands() == {"office_hello": False}
    assert (await client.post("/api/addons/office/enable")).status_code == 200
    assert await commands() == {"office_hello": True}
    assert (await client.delete("/api/addons/office")).status_code == 204
    assert await commands() == {}


async def test_compiled_libraries_live_outside(client: Any) -> None:
    def pip(_requirements: Path, target: Path) -> None:
        target.mkdir(parents=True)
        (target / "native.pyd").write_bytes(b"x")

    addons = addons_of(client._transport.app.state)
    addons._pip = pip
    out = io.BytesIO(package())
    with zipfile.ZipFile(out, "a") as z:
        z.writestr("requirements.txt", "native\n")
    for _ in range(2):
        assert (await client.post("/api/addons/upload", content=out.getvalue())).status_code == 200
    folder = addons.folder("office")
    site = addons.site(folder)
    assert not (folder / "site").exists() and (site / "native.pyd").is_file()
    assert [p.name for p in site.parent.iterdir()] == [site.name] and str(site) in sys.path
    assert (await client.delete("/api/addons/office")).status_code == 204
    assert not list(site.parent.glob("*")) and str(site) not in sys.path
