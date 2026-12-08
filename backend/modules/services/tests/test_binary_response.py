# SPDX-License-Identifier: LicenseRef-ABPM
"""Odpowiedź binarna (obraz z http.cat) trafia do magazynu plików, wynik niesie tylko opis pliku."""

from __future__ import annotations

import json

import httpx

from app.core.outbound import HttpFactory

JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01" + b"\x00" * 64
SPEC = {
    "openapi": "3.0.0",
    "info": {"title": "HTTP Cat"},
    "servers": [{"url": "https://http.cat"}],
    "paths": {
        "/{code}": {
            "get": {
                "operationId": "getCat",
                "parameters": [
                    {"name": "code", "in": "path", "required": True, "schema": {"type": "string"}}
                ],
            }
        }
    },
}


async def test_image_response_is_stored_as_file(client, container):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=JPEG, headers={"content-type": "image/jpeg"})

    container.services.http = HttpFactory(transport=httpx.MockTransport(handler))
    r = await client.post("/api/services", json={"source": {"text": json.dumps(SPEC)}})
    assert r.status_code == 201, r.text
    svc = r.json()
    r = await client.post(
        f"/api/services/{svc['id']}/operations/get_cat/call", json={"args": {"code": "404"}}
    )
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["ok"] and out["content_type"] == "image/jpeg"
    ref = out["body"]["$file"]
    assert ref["name"] == "404.jpg" and ref["size"] == len(JPEG)
    got = await client.get(f"/api/files/{ref['id']}")
    assert got.content == JPEG and got.headers["content-type"] == "image/jpeg"


async def test_json_response_stays_json(client, container):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"a": 1})

    container.services.http = HttpFactory(transport=httpx.MockTransport(handler))
    svc = (await client.post("/api/services", json={"source": {"text": json.dumps(SPEC)}})).json()
    r = await client.post(
        f"/api/services/{svc['id']}/operations/get_cat/call", json={"args": {"code": "200"}}
    )
    assert r.json()["body"] == {"a": 1}
