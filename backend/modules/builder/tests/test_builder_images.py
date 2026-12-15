# SPDX-License-Identifier: LicenseRef-ABPM
"""Budowniczy: zdjęcie do biblioteki z pliku i lista zdjęć."""

from __future__ import annotations

import json

from modules import builder, mcp_gateway
from modules.agents import ResolvedAgentSpec
from modules.builder.images import ADD_IMAGE_TOOL, IMAGE_TOOLS, LIST_IMAGES_TOOL
from modules.builder.tests.test_builder_resources import _call

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def test_image_tools_in_every_scope():
    tools = builder.tools_for(ResolvedAgentSpec(name="Bud", builder=["pages"]))
    assert all(t in tools for t in IMAGE_TOOLS)
    assert not any(t in builder.tools_for(ResolvedAgentSpec(name="Bud")) for t in IMAGE_TOOLS)


async def _headers(container, client):
    await client.get("/api/agents")
    from modules import identity

    async with container.db.sessionmaker() as s:
        uid = (await identity.resolve_principal(s)).user_id
        token = await mcp_gateway.issue(
            s, tools=[], builtins=list(IMAGE_TOOLS), run_id="run-m", agent_id="agent-m", user_id=uid
        )
        await s.commit()
    return {"Authorization": f"Bearer {token}"}


async def test_agent_adds_image_from_file_and_lists_it(client, container):
    h = await _headers(container, client)
    up = await client.post("/api/files", files={"file": ("logo firmy.png", PNG, "image/png")})
    err, text = await _call(client, h, ADD_IMAGE_TOOL, file={"$file": up.json()})
    assert not err, text
    img = json.loads(text)
    assert img["name"] == "logo firmy" and img["content_type"] == "image/png"
    assert (await client.get(f"/api/images/{img['id']}/file")).content == PNG

    err, text = await _call(client, h, ADD_IMAGE_TOOL, file=up.json()["id"], name="Logo")
    assert not err and json.loads(text)["name"] == "Logo"
    err, text = await _call(client, h, LIST_IMAGES_TOOL, q="logo")
    assert not err and json.loads(text)["total"] == 2


async def test_agent_image_rejects_non_image_and_missing_file(client, container):
    h = await _headers(container, client)
    err, text = await _call(client, h, ADD_IMAGE_TOOL, file={"x": 1})
    assert err and "file" in text
    up = await client.post("/api/files", files={"file": ("a.txt", b"tekst", "text/plain")})
    err, text = await _call(client, h, ADD_IMAGE_TOOL, file=up.json()["id"])
    assert err and "obraz" in text.lower()
