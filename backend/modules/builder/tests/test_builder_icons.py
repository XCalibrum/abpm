# SPDX-License-Identifier: LicenseRef-ABPM
"""Budowniczy: własna ikona elementu z pliku i jej usunięcie."""

from __future__ import annotations

import json

from modules import builder, mcp_gateway
from modules.agents import ResolvedAgentSpec
from modules.builder.helpers import LINKS
from modules.builder.icons import ICON_PERMS, ICON_TOOL
from modules.builder.tests.test_builder_resources import _call

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def test_icon_tool_in_every_scope_and_covers_every_linked_kind():
    assert ICON_TOOL in builder.tools_for(ResolvedAgentSpec(name="Bud", builder=["pages"]))
    assert ICON_TOOL not in builder.tools_for(ResolvedAgentSpec(name="Bud"))
    assert set(ICON_PERMS) == set(LINKS) - {
        "form_template",
        "guide",
        "role",
    }  # te nie mają własnych ikon


async def _icon_headers(container, client):
    await client.get("/api/agents")  # tworzy administratora
    from modules import identity

    async with container.db.sessionmaker() as s:
        uid = (await identity.resolve_principal(s)).user_id
        token = await mcp_gateway.issue(
            s, tools=[], builtins=[ICON_TOOL], run_id="run-i", agent_id="agent-i", user_id=uid
        )
        await s.commit()
    return {"Authorization": f"Bearer {token}"}


async def test_agent_sets_icon_from_file_then_removes_it(client, container):
    h = await _icon_headers(container, client)
    up = await client.post("/api/files", files={"file": ("logo.png", PNG, "image/png")})
    ref = {"$file": up.json()}
    err, text = await _call(client, h, ICON_TOOL, kind="service", id="s1", file=ref)
    assert not err, text
    out = json.loads(text)
    assert out["icon"] == "image/png" and out["link"] == "/config/services/s1"
    assert "service:s1" in (await client.get("/api/icons")).json()
    assert (await client.get("/api/icons/service/s1")).content == PNG

    err, text = await _call(client, h, ICON_TOOL, kind="service", id="s1")
    assert not err and json.loads(text)["removed"] is True
    assert (await client.get("/api/icons")).json() == {}


async def test_agent_icon_rejects_unknown_kind_and_non_image(client, container):
    h = await _icon_headers(container, client)
    err, text = await _call(client, h, ICON_TOOL, kind="user", id="u1")
    assert err and "kind" in text
    up = await client.post("/api/files", files={"file": ("a.txt", b"tekst", "text/plain")})
    err, text = await _call(client, h, ICON_TOOL, kind="agent", id="a1", file=up.json()["id"])
    assert err and "obraz" in text.lower()
