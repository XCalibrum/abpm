# SPDX-License-Identifier: LicenseRef-ABPM
"""Host dodatków: instalacja z ZIP, ładowanie bez restartu, uprawnienia i bezpieczne rozpakowanie."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import pytest

from app.core.errors import DomainError
from modules.addons.service import unpack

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
    return tmp_path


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
