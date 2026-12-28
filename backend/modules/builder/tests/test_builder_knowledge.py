# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzia wiedzy Budowniczego: źródło z adresem, linki i granice tego, co ustawia agent."""

from __future__ import annotations

import json

from modules.builder.tests.test_builder_resources import _call, _headers


async def test_url_source_with_links_and_human_only_settings(client, container):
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
        config={"check_minutes": 120},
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
    assert (link, True) in [(i["ref"], i["include_children"]) for i in items]

    err, text = await _call(client, h, "builder_refresh_knowledge", id=kid)
    assert not err and json.loads(text)["refreshing"] == 2, text

    err, text = await _call(
        client,
        h,
        "builder_update_knowledge",
        id=kid,
        kind="url",
        title="Docs",
        value="https://acme.atlassian.net/wiki",
        config={"check_minutes": 120},
    )
    assert not err, text
    config = (await client.get(f"/api/knowledge/{kid}")).json()["config"]
    assert config["check_minutes"] == 120


async def test_knowledge_relations_add_change_and_list(client, container):
    h = await _headers(container, client)
    err, text = await _call(
        client, h, "builder_create_knowledge", kind="text", title="Docs", value="# A\ntreść"
    )
    assert not err, text
    kid = json.loads(text)["id"]
    err, text = await _call(
        client,
        h,
        "builder_save_knowledge_relation",
        id=kid,
        kind="issue",
        value="DEMO-7",
        title="Historyjka",
    )
    assert not err, text
    rid = json.loads(text)["relation_id"]
    err, text = await _call(
        client, h, "builder_save_knowledge_relation", id=kid, relation_id=rid, note="gotowe"
    )
    assert not err, text
    err, text = await _call(client, h, "builder_list_knowledge_relations", id=kid, q="DEMO-7")
    assert not err, text
    [item] = json.loads(text)["items"]
    assert (item["value"], item["title"], item["note"]) == ("DEMO-7", "Historyjka", "gotowe")
    assert item["origin"] == "agent"
    err, text = await _call(
        client, h, "builder_save_knowledge_relation", id=kid, kind="x", value="y"
    )
    assert err and "rodzaj" in text.lower()


async def test_restricted_run_does_not_edit_a_public_relation(client, container):
    h = await _headers(container, client)
    err, text = await _call(
        client, h, "builder_create_knowledge", kind="text", title="Docs", value="# A"
    )
    assert not err, text
    kid = json.loads(text)["id"]
    err, text = await _call(
        client, h, "builder_save_knowledge_relation", id=kid, kind="issue", value="DEMO-7"
    )
    assert not err, text
    rid = json.loads(text)["relation_id"]
    await container.sources.mark_restricted("run-b5")
    err, text = await _call(
        client, h, "builder_save_knowledge_relation", id=kid, relation_id=rid, note="tajne"
    )
    assert err and "zawężon" in text, text
    err, text = await _call(client, h, "builder_list_knowledge_relations", id=kid)
    assert not err and json.loads(text)["items"][0]["note"] == "", text
