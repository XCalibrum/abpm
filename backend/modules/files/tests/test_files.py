# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import json

import pytest

from modules.files import file_id, is_binary, safe_name

JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01" + b"\x00" * 64


@pytest.mark.parametrize(
    ("ctype", "data", "expected"),
    [
        ("image/jpeg", JPEG, True),
        ("application/pdf", b"%PDF-1.7", True),
        ("image/svg+xml", b"<svg/>", True),
        ("application/json", b'{"a": 1}', False),
        ("text/plain; charset=utf-8", "zażółć".encode(), False),
        ("application/vnd.api+json", b"{}", False),
        ("", b"zwykly tekst", False),
        ("", JPEG, True),
    ],
)
def test_is_binary_by_type_then_bytes(ctype, data, expected):
    assert is_binary(ctype, data) is expected


def test_safe_name_strips_path_and_adds_extension():
    assert safe_name("../../404", "image/jpeg") == "404.jpg"
    assert safe_name("a:b*c.png", "image/png") == "a_b_c.png"
    assert safe_name("", "application/pdf") == "plik.pdf"


def test_file_id_accepts_ref_description_json_text_and_bare_id():
    fid = "0b5c1f4e-8f0a-4c1e-9a3e-2f6d7c8b9a01"
    assert file_id({"$file": {"id": fid, "name": "a.jpg"}}) == fid
    assert file_id({"id": fid}) == fid
    assert file_id(json.dumps({"$file": {"id": fid}})) == fid
    assert file_id(fid) == fid
    assert file_id("kot.jpg") is None and file_id({"name": "x"}) is None


async def test_upload_then_download_inline_image_and_attachment_otherwise(client):
    r = await client.post("/api/files", files={"file": ("kot.jpg", JPEG, "image/jpeg")})
    assert r.status_code == 201, r.text
    ref = r.json()
    assert ref["name"] == "kot.jpg" and ref["content_type"] == "image/jpeg"
    assert ref["size"] == len(JPEG)
    got = await client.get(f"/api/files/{ref['id']}")
    assert got.status_code == 200 and got.content == JPEG
    assert got.headers["content-type"] == "image/jpeg"
    assert got.headers["content-disposition"].startswith("inline")
    assert got.headers["x-content-type-options"] == "nosniff"
    assert "sandbox" in got.headers["content-security-policy"]
    forced = await client.get(f"/api/files/{ref['id']}?download=true")
    assert forced.headers["content-disposition"].startswith("attachment")

    svg = await client.post(
        "/api/files", files={"file": ("x.svg", b"<svg onload='x()'/>", "image/svg+xml")}
    )
    got = await client.get(f"/api/files/{svg.json()['id']}")
    assert got.headers["content-disposition"].startswith("attachment")


async def test_missing_file_is_404(client):
    r = await client.get("/api/files/00000000-0000-0000-0000-000000000000")
    assert r.status_code == 404
