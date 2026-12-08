# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import json

from modules.files.icons import sniff_image

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01" + b"\x00" * 64
WEBP = b"RIFF\x20\x00\x00\x00WEBPVP8 " + b"\x00" * 64


def test_sniff_image_by_bytes_not_by_name():
    assert sniff_image(PNG) == "image/png"
    assert sniff_image(JPEG) == "image/jpeg"
    assert sniff_image(WEBP) == "image/webp"
    assert sniff_image(b"GIF89a....") == "image/gif"
    assert sniff_image(b"<svg onload='x()'/>") is None


async def test_save_icon_with_source_and_crop_then_read_back(client):
    crop = json.dumps({"x": 0.1, "y": 0.2, "zoom": 1.5, "rotate": 90})
    r = await client.put(
        "/api/icons/agent/a1",
        files={"icon": ("i.webp", WEBP, "image/webp"), "source": ("kot.jpg", JPEG, "image/jpeg")},
        data={"crop": crop},
    )
    assert r.status_code == 200, r.text
    meta = r.json()
    assert meta["kind"] == "agent" and meta["id"] == "a1" and meta["crop"]["zoom"] == 1.5

    versions = (await client.get("/api/icons")).json()
    assert versions["agent:a1"] == meta["version"]
    assert (await client.get("/api/icons?kind=service")).json() == {}

    icon = await client.get(f"/api/icons/agent/a1?v={meta['version']}")
    assert icon.status_code == 200 and icon.content == WEBP
    assert icon.headers["content-type"] == "image/webp"
    assert "immutable" in icon.headers["cache-control"]
    assert icon.headers["x-content-type-options"] == "nosniff"
    source = await client.get("/api/icons/agent/a1/source")
    assert source.content == JPEG and source.headers["content-type"] == "image/jpeg"


async def test_icon_without_source_serves_icon_as_source_and_replaces_previous(client):
    await client.put("/api/icons/service/s1", files={"icon": ("a.png", PNG, "image/png")})
    r = await client.put("/api/icons/service/s1", files={"icon": ("b.webp", WEBP, "image/webp")})
    assert r.status_code == 200 and r.json()["crop"] is None
    assert (await client.get("/api/icons/service/s1/source")).content == WEBP
    assert list((await client.get("/api/icons")).json()) == ["service:s1"]


async def test_rejects_svg_spoofed_type_too_large_and_bad_crop(client):
    svg = await client.put(
        "/api/icons/agent/a1", files={"icon": ("x.png", b"<svg onload='x()'/>", "image/png")}
    )
    assert svg.status_code == 422
    assert svg.json()["error"]["issues"][0]["code"] == "icons.not_image"
    big = await client.put(
        "/api/icons/agent/a1", files={"icon": ("x.png", PNG + b"\x00" * 300_000, "image/png")}
    )
    assert big.status_code == 422 and big.json()["error"]["issues"][0]["code"] == "icons.too_large"
    crop = await client.put(
        "/api/icons/agent/a1", files={"icon": ("x.png", PNG, "image/png")}, data={"crop": "[1]"}
    )
    assert crop.status_code == 422 and crop.json()["error"]["issues"][0]["path"] == "crop"
    assert (await client.get("/api/icons")).json() == {}


async def test_bad_target_and_missing_icon_are_not_found(client):
    r = await client.put("/api/icons/Agent!/a1", files={"icon": ("x.png", PNG, "image/png")})
    assert r.status_code == 404
    assert (await client.get("/api/icons/agent/none")).status_code == 404
    assert (await client.get("/api/icons/agent/none/meta")).json() is None


async def test_delete_icon_is_idempotent(client):
    await client.put("/api/icons/process/p1", files={"icon": ("a.png", PNG, "image/png")})
    assert (await client.delete("/api/icons/process/p1")).status_code == 204
    assert (await client.delete("/api/icons/process/p1")).status_code == 204
    assert (await client.get("/api/icons")).json() == {}
