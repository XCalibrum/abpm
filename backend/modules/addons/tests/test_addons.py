# SPDX-License-Identifier: LicenseRef-ABPM
"""Host dodatków: instalacja z ZIP, ładowanie bez restartu, uprawnienia i bezpieczne rozpakowanie."""

from __future__ import annotations

import io
import json
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.errors import DomainError
from modules.addons.service import Addons, unpack

CODE = """
from fastapi import APIRouter, Depends

def create(host):
    router = APIRouter()

    @router.get("/hello")
    async def hello(p=Depends(host.current_user)):
        return {"text": "VERSION", "user": p.user_id}

    @router.post("/admin")
    async def admin(p=Depends(host.admin)):
        return {"ok": True}

    return router
"""


def package(version: str = "1", **manifest: object) -> bytes:
    data = {"id": "demo", "module": "demo_addon", "api_version": 1, "version": version, **manifest}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("addon.json", json.dumps(data))
        z.writestr("python/demo_addon/__init__.py", CODE.replace("VERSION", version))
        z.writestr("web/index.js", "export const Page = () => null;")
    return out.getvalue()


@pytest.fixture
def data_dir(settings, tmp_path: Path):
    settings.data_dir = str(tmp_path)
    yield tmp_path
    # każdy test ma własny katalog, a moduł dodatku nazywa się tak samo
    sys.path[:] = [x for x in sys.path if not x.startswith(str(tmp_path))]
    for name in [n for n in sys.modules if n.startswith("demo_addon")]:
        del sys.modules[name]


async def test_update_from_file_refuses_another_addon(data_dir, client):
    response = await client.post("/api/addons/upload?expected=inny", content=package())
    assert response.status_code == 422, response.text
    assert (await client.get("/api/addons")).json()["installed"] == []


async def test_install_load_update_and_remove(data_dir, client):
    installed = await client.post("/api/addons/upload", content=package("1"))
    assert installed.status_code == 200, installed.text
    listing = (await client.get("/api/addons")).json()
    assert [a["id"] for a in listing["installed"]] == ["demo"]
    assert (await client.get("/api/x/demo/hello")).json()["text"] == "1"
    assert (await client.post("/api/x/demo/admin")).status_code == 200
    assert "Page" in (await client.get("/api/addons/demo/web/index.js")).text

    assert (await client.post("/api/addons/upload", content=package("2"))).status_code == 200
    assert (await client.get("/api/x/demo/hello")).json()["text"] == "2"

    assert (await client.delete("/api/addons/demo")).status_code == 204
    assert (await client.get("/api/x/demo/hello")).status_code == 404


async def test_addon_without_interface_gives_no_script_address(data_dir, client):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(
            "addon.json", json.dumps({"id": "demo", "module": "demo_addon", "api_version": 1})
        )
        z.writestr("python/demo_addon/__init__.py", CODE)
    installed = await client.post("/api/addons/upload", content=out.getvalue())
    assert installed.status_code == 200, installed.text
    assert installed.json()["web"] == ""
    assert (await client.get("/api/addons")).json()["installed"][0]["web"] == ""


async def test_web_does_not_leave_the_addon_folder(data_dir, client):
    await client.post("/api/addons/upload", content=package())
    response = await client.get("/api/addons/demo/web/%2e%2e/addon.json")
    assert response.status_code == 404


async def test_wrong_api_version_is_refused(data_dir, client):
    response = await client.post("/api/addons/upload", content=package(api_version=99))
    assert response.status_code == 422
    assert (await client.get("/api/addons")).json()["installed"] == []


def test_zip_cannot_write_outside_target(tmp_path: Path):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("../evil.py", "x")
    with pytest.raises(DomainError):
        unpack(out.getvalue(), tmp_path / "target")
    assert not (tmp_path / "evil.py").exists()


async def test_disable_keeps_everything_and_enable_brings_it_back(data_dir, client):
    await client.post("/api/addons/upload", content=package("1"))
    assert (await client.get("/api/x/demo/hello")).status_code == 200

    off = await client.post("/api/addons/demo/disable")
    assert off.status_code == 200, off.text
    listing = (await client.get("/api/addons")).json()
    assert [(a["id"], a["enabled"]) for a in listing["installed"]] == [("demo", False)]
    refused = await client.get("/api/x/demo/hello")
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "addons.disabled"

    # aktualizacja nie włącza z powrotem
    assert (await client.post("/api/addons/upload", content=package("2"))).status_code == 200
    assert (await client.get("/api/x/demo/hello")).status_code == 409

    assert (await client.post("/api/addons/demo/enable")).status_code == 200
    assert (await client.get("/api/x/demo/hello")).json()["text"] == "2"


async def test_disabled_addon_can_be_removed_and_comes_back_enabled(data_dir, client):
    await client.post("/api/addons/upload", content=package())
    await client.post("/api/addons/demo/disable")
    assert (await client.delete("/api/addons/demo")).status_code == 204
    await client.post("/api/addons/upload", content=package())
    assert (await client.get("/api/x/demo/hello")).status_code == 200


def test_mcp_server_of_a_disabled_addon_is_blocked(tmp_path: Path):
    addons = Addons(tmp_path, lambda: None)
    folder = addons.root / "demo"
    folder.mkdir(parents=True)
    own = SimpleNamespace(transport="stdio", command="python", args=[str(folder / "server.py")])
    other = SimpleNamespace(transport="stdio", command="python", args=[str(tmp_path / "x.py")])
    assert addons.blocked_server(own) is None
    (addons.root / ".disabled-demo").touch()
    assert "wyłączony" in (addons.blocked_server(own) or "")
    assert addons.blocked_server(other) is None


async def test_updates_shows_newer_release_of_catalog_addon(data_dir):
    asked: list[str] = []
    releases: dict[str, str | None] = {"version": "1.10.0"}

    async def latest(homepage: str) -> str | None:
        asked.append(homepage)
        return releases["version"]

    addons = Addons(data_dir, lambda: SimpleNamespace(), latest=latest)
    for addon_id, version in (("udm", "1.9"), ("demo", "1")):
        folder = addons.folder(addon_id)
        folder.mkdir(parents=True)
        manifest = {"id": addon_id, "module": "demo_addon", "api_version": 1, "version": version}
        (folder / "addon.json").write_text(json.dumps(manifest), encoding="utf-8")

    assert await addons.updates() == {"udm": {"latest": "1.10.0", "newer": True}}
    await addons.updates()
    assert asked == [
        "https://github.com/XCalibrum/xbpm-udm"
    ]  # zapamiętane, spoza katalogu bez pytania

    addons._releases.clear()
    releases["version"] = "1.9.0"
    assert (await addons.updates())["udm"]["newer"] is False
    addons._releases.clear()
    releases["version"] = None
    assert await addons.updates() == {}
