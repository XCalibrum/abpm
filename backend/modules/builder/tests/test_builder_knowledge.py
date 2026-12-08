# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzia wiedzy Budowniczego: źródło Confluence, linki i granice tego, co ustawia agent."""

from __future__ import annotations

import json

from modules.builder.tests.test_builder_resources import _call, _headers


async def test_confluence_source_with_links_and_human_only_settings(client, container):
    h = await _headers(container, client)
    denied = await _call(
        client,
        h,
        "builder_create_knowledge",
        kind="url",
        title="Docs",
        value="https://acme.atlassian.net/wiki",
        config={"mcp_server_id": "x", "mcp_tools": ["delete_page"]},
    )
    assert denied[0] and "człowiek" in denied[1]

    err, text = await _call(
        client,
        h,
        "builder_create_knowledge",
        kind="url",
        title="Docs",
        value="https://acme.atlassian.net/wiki",
        config={"check_minutes": 120, "flavor": "cloud"},
    )
    assert not err, text
    kid = json.loads(text)["id"]

    link = "https://acme.atlassian.net/wiki/spaces/PAY/pages/100/Payments"
    err, text = await _call(
        client, h, "builder_add_knowledge_links", id=kid, links=[link], include_children=True
    )
    assert not err, text
    assert json.loads(text)["added"] == 1
    items = (await client.get(f"/api/knowledge/{kid}/index")).json()["items"]
    assert [(i["ref"], i["include_children"]) for i in items] == [(link, True)]

    err, text = await _call(client, h, "builder_refresh_knowledge", id=kid)
    assert not err and json.loads(text)["refreshing"] == 1, text

    foreign = await _call(
        client, h, "builder_add_knowledge_links", id=kid, links=["https://evil.test/pages/1"]
    )
    assert foreign[0] and "spoza adresu" in foreign[1]

    err, text = await _call(
        client,
        h,
        "builder_update_knowledge",
        id=kid,
        kind="url",
        title="Docs",
        value="https://acme.atlassian.net/wiki",
        config={"flavor": "cloud"},
    )
    assert not err, text
    config = (await client.get(f"/api/knowledge/{kid}")).json()["config"]
    assert (config["check_minutes"], config["flavor"]) == (120, "cloud")
