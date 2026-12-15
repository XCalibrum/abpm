# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import struct

from httpx import AsyncClient

from modules.files.images import dimensions

PNG = (
    b"\x89PNG\r\n\x1a\n"
    + struct.pack(">I", 13)
    + b"IHDR"
    + struct.pack(">II", 200, 100)
    + b"\x08\x06\x00\x00\x00"
    + b"\x00" * 16
)
JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00" + (
    b"\xff\xc0\x00\x11\x08" + struct.pack(">HH", 30, 60) + b"\x03" + b"\x00" * 9
)


def test_dimensions_from_headers():
    assert dimensions("image/png", PNG) == (200, 100)
    assert dimensions("image/jpeg", JPEG) == (60, 30)
    assert dimensions("image/gif", b"GIF89a" + struct.pack("<HH", 7, 9)) == (7, 9)
    assert dimensions("image/png", b"\x89PNG") == (0, 0)


async def test_upload_list_search_rename_delete(client):
    r = await client.post("/api/images", files={"file": ("kot domowy.png", PNG, "image/png")})
    assert r.status_code == 201, r.text
    img = r.json()
    assert img["name"] == "kot domowy" and (img["width"], img["height"]) == (200, 100)
    await client.post("/api/images", files={"file": ("pies.jpg", JPEG, "image/jpeg")})

    page = (await client.get("/api/images?limit=1")).json()
    assert page["total"] == 2 and len(page["items"]) == 1
    assert (await client.get("/api/images?q=KOT")).json()["total"] == 1

    r = await client.patch(f"/api/images/{img['id']}", json={"name": "Kotek"})
    assert r.status_code == 200 and r.json()["name"] == "Kotek"
    assert (await client.delete(f"/api/images/{img['id']}")).status_code == 204
    assert (await client.get(f"/api/images/{img['id']}/file")).status_code == 404


async def test_file_is_public_and_cached(client):
    img = (await client.post("/api/images", files={"file": ("a.png", PNG, "image/png")})).json()
    async with AsyncClient(transport=client._transport, base_url="http://test") as anon:
        got = await anon.get(f"/api/images/{img['id']}/file?v={img['version']}")
    assert got.status_code == 200 and got.content == PNG
    assert got.headers["content-type"] == "image/png"
    assert "immutable" in got.headers["cache-control"]
    assert got.headers["x-content-type-options"] == "nosniff"


async def test_rejects_svg_spoofed_and_empty(client):
    svg = await client.post(
        "/api/images", files={"file": ("x.png", b"<svg onload='x()'/>", "image/png")}
    )
    assert svg.status_code == 422 and "images.not_image" in svg.text
    empty = await client.post("/api/images", files={"file": ("x.png", b"", "image/png")})
    assert empty.status_code == 422
