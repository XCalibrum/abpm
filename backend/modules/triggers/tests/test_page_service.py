# SPDX-License-Identifier: LicenseRef-ABPM
"""Usługa „Strona”: kto włącza i edytuje link, usunięcie, agent bez dostępu i migracja istniejących linków."""

from __future__ import annotations

import json

import pytest

from app.core.errors import DomainError
from modules import triggers
from modules.builder.tests.test_builder_resources import _call, _headers, rpc
from modules.identity import User, principal_for
from modules.pages.tests.test_navigation import _page
from modules.pages.tests.test_public import _base, _enable

TEXT = [{"id": "t", "type": "markdown", "text": "Witaj"}]


async def _user(client, name: str, *roles: str) -> str:
    r = await client.post("/api/users", json={"username": name, "roles": list(roles)})
    return r.json()["id"]


async def _act_as(client, container, user_id: str) -> None:
    async with container.db.sessionmaker() as s:
        user = await s.get(User, user_id)
        assert user is not None
        client._transport.app.state.identity_stub_principal = await principal_for(s, user)


async def _new(client, page_id: str, name: str = "Usługa"):
    body = {"name": name, "kind": "page", "config": {"page_id": page_id}}
    return await client.post("/api/trigger-services", json=body)


async def test_only_page_editors_who_own_the_service_manage_the_link(client, container):
    page = (await _page(client, "Oferta", TEXT))["id"]
    author = await _user(client, "autor", "process_author")  # object.manage bez usług
    other = await _user(client, "inny", "process_author")
    config = await _user(client, "konfig", "configurator")  # trigger.manage bez stron
    runner = await _user(client, "wykonawca", "executor")

    for denied in (config, runner):
        await _act_as(client, container, denied)
        assert (await _new(client, page)).status_code == 403

    await _act_as(client, container, author)
    made = await _new(client, page)
    assert made.status_code == 201, made.text
    sid = made.json()["id"]
    base = f"/api/trigger-services/{sid}"
    assert (await _new(client, page, "Druga")).status_code == 409
    token = await _enable(client, page)
    # ikonę zmienia edytor stron, choć nie ma uprawnień do usług
    png = {"icon": ("a.png", b"\x89PNG\r\n\x1a\n" + b"0" * 16, "image/png")}
    assert (await client.put(f"/api/icons/trigger/{sid}", files=png)).status_code == 200
    listed = (await client.get("/api/trigger-services")).json()["items"]
    assert [(i["id"], i["enabled"], i["page"]["name"]) for i in listed] == [(sid, True, "Oferta")]
    # bez uprawnień do usług nie zakłada innych rodzajów
    webhook = {"name": "W", "kind": "webhook", "event_name": "x"}
    assert (await client.post("/api/trigger-services", json=webhook)).status_code == 403
    # włączanie tylko zapisem zgody, nie ogólnym Start i Stop
    assert (await client.post(f"{base}/start")).status_code == 403

    for denied in (other, config, runner):
        await _act_as(client, container, denied)
        for r in (
            await client.get(f"{base}/public"),
            await client.put(f"{base}/public", json={"enabled": False}),
            await client.post(f"{base}/public/rotate"),
            await client.get(f"{base}/devices"),
            await client.post(f"{base}/devices", json={"name": "T"}),
            await client.delete(base),
        ):
            assert r.status_code in (403, 404), (denied, r.request.url, r.status_code)
    assert (await client.get(f"/api/public-pages/{token}")).status_code == 200


async def test_general_switches_and_agent_cannot_touch_page_service(client, container):
    page = (await _page(client, "Oferta", TEXT))["id"]
    sid = (await _base(client, page)).rsplit("/", 1)[1]
    for tail in ("start", "stop", "token"):
        assert (await client.post(f"/api/trigger-services/{sid}/{tail}")).status_code == 422
    h = await _headers(container, client)
    # agent nie zakłada takiej usługi: rodzaju nie ma wśród dozwolonych w narzędziu
    assert triggers.PAGE not in triggers.KINDS
    for tool, args in (
        ("builder_set_trigger_running", {"running": True}),
        ("builder_set_trigger_external", {"external": False}),
        ("builder_set_trigger_sample", {"sample": {"kind": "json", "json": {}}}),
    ):
        sent = await client.post("/api/mcp", json=rpc(tool, id=sid, **args), headers=h)
        # odmowa: błąd narzędzia albo całego wywołania
        answer = sent.json()
        assert "error" in answer or answer["result"]["isError"], (tool, answer)
    # usuwanie bez człowieka (narzędzie Budowniczego, dodatek) jest odmawiane
    async with container.db.sessionmaker() as s:
        with pytest.raises(DomainError):
            await triggers.delete_service(s, sid)
    _, text = await _call(client, h, "builder_list_triggers")
    [item] = json.loads(text)["items"]
    assert item["kind"] == "page" and item["page"] == "Oferta" and item["enabled"] is False
    assert (await client.get(f"/api/trigger-services/{sid}")).status_code == 200


async def test_delete_turns_off_link_and_devices_and_page_delete_removes_service(client):
    page = (await _page(client, "Oferta", TEXT))["id"]
    token = await _enable(client, page)
    base = await _base(client, page)
    assert (await client.post(f"{base}/devices", json={"name": "Recepcja"})).status_code == 201
    assert (await client.delete(base)).status_code == 204
    assert (await client.get(f"/api/public-pages/{token}")).status_code == 404
    fresh = await _base(client, page)
    state = (await client.get(f"{fresh}/public")).json()
    assert not state["enabled"] and state["path"] is None
    assert (await client.get(f"{fresh}/devices")).json()["total"] == 0
    assert (await client.delete(f"/api/pages/{page}")).status_code == 204
    assert (await client.get("/api/trigger-services")).json()["items"] == []


async def test_changed_text_is_reported_as_waiting_for_consent(client):
    page = await _page(client, "Oferta", TEXT)
    await _enable(client, page["id"])
    components = [*TEXT, {"id": "n", "type": "markdown", "text": "Nowe"}]
    r = await client.put(
        f"/api/pages/{page['id']}", json={"name": "Oferta", "components": components}
    )
    assert r.status_code == 200, r.text
    [item] = (await client.get("/api/trigger-services")).json()["items"]
    assert item["page"]["stale"] == 1
