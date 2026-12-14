# SPDX-License-Identifier: LicenseRef-ABPM
"""Budowniczy: usługi wyzwalające i przykładowe żądanie (etap 7)."""

from __future__ import annotations

import json

from modules import builder
from modules.agents import ResolvedAgentSpec
from modules.builder.tests.test_builder_resources import _call, _headers


def test_triggers_scope_has_trigger_tools():
    got = set(builder.tools_for(ResolvedAgentSpec(name="Bud", builder=["triggers"])))
    assert {"builder_list_triggers", "builder_create_trigger", "builder_set_trigger_sample"} <= got


def test_scopes_mcp_knowledge_triggers_are_separate():
    def tools(*scopes):
        return set(builder.tools_for(ResolvedAgentSpec(name="Bud", builder=list(scopes))))

    assert "builder_create_trigger" not in tools("processes", "services")
    assert "builder_create_mcp_server" not in tools("services")
    assert "builder_create_mcp_server" in tools("mcp")
    assert "builder_create_knowledge" not in tools("skills")
    assert "builder_create_knowledge" in tools("knowledge")


async def test_agent_creates_trigger_with_sample_and_changes_it(client, container):
    h = await _headers(container, client)
    sample = {"kind": "json", "json": {"order": {"no": "Z1"}}}
    err, text = await _call(
        client,
        h,
        "builder_create_trigger",
        name="Formularz",
        kind="webhook",
        event_name="zamowienie",
        sample=sample,
    )
    assert not err, text
    out = json.loads(text)
    assert out["has_sample"] is True and out["link"] == f"/config/triggers/{out['id']}"
    got = await client.get("/api/trigger-services/event-sample", params={"event": "zamowienie"})
    assert got.json()["payload"] == {"order": {"no": "Z1"}}
    files = {"kind": "files", "files": [{"name": "a.pdf"}]}
    err, text = await _call(client, h, "builder_set_trigger_sample", id=out["id"], sample=files)
    assert not err, text
    got = await client.get("/api/trigger-services/event-sample", params={"event": "zamowienie"})
    assert got.json()["payload"]["files"][0]["$file"]["name"] == "a.pdf"
    err, text = await _call(client, h, "builder_list_triggers")
    assert not err and [i["name"] for i in json.loads(text)["items"]] == ["Formularz"]
    err, text = await _call(
        client, h, "builder_set_trigger_sample", id=out["id"], sample={"kind": "xml"}
    )
    assert err
    err, text = await _call(client, h, "builder_set_trigger_running", id=out["id"], running=False)
    assert not err and json.loads(text)["enabled"] is False


async def test_agent_creates_soap_receiver(client, container):
    h = await _headers(container, client)
    err, text = await _call(
        client, h, "builder_create_trigger", name="Wnioski SOAP", kind="soap", event_name="wniosek"
    )
    assert not err, text
    out = json.loads(text)
    assert out["kind"] == "soap"
    shown = await client.get(f"/api/trigger-services/{out['id']}/token")
    assert shown.json()["hook_path"].startswith("/api/soap/")


async def test_agent_creates_schedule_for_process(client, container):
    h = await _headers(container, client)
    err, text = await _call(
        client,
        h,
        "builder_create_trigger",
        name="Raport co rano",
        kind="schedule",
        event_name="raport_rano",
        config={"cron": "0 8 * * 1-5"},
    )
    assert not err, text
    out = json.loads(text)
    assert (out["kind"], out["cron"], out["event_name"]) == (
        "schedule",
        "0 8 * * 1-5",
        "raport_rano",
    )
    err, text = await _call(
        client,
        h,
        "builder_create_trigger",
        name="Zły",
        kind="schedule",
        event_name="z",
        config={"cron": "x"},
    )
    assert err and "cron" in text


async def test_agent_opens_and_closes_trigger_for_outside(client, container):
    h = await _headers(container, client)
    err, text = await _call(
        client, h, "builder_create_trigger", name="Sklep", kind="webhook", event_name="zamowienie"
    )
    assert not err and "external" not in json.loads(text)
    svc_id = json.loads(text)["id"]
    err, text = await _call(client, h, "builder_set_trigger_external", id=svc_id, external=True)
    assert err and "bridge" in text
    r = await client.put("/api/settings/triggers.bridge_enabled", json={"value": True})
    assert r.status_code == 200, r.text
    err, text = await _call(client, h, "builder_set_trigger_external", id=svc_id, external=True)
    assert not err and json.loads(text)["external"] is True, text
    err, text = await _call(client, h, "builder_set_trigger_external", id=svc_id, external=False)
    assert not err and "external" not in json.loads(text)
    err, text = await _call(
        client,
        h,
        "builder_create_trigger",
        name="Zegar",
        kind="schedule",
        event_name="z",
        config={"cron": "0 8 * * *"},
    )
    assert not err, text
    err, text = await _call(
        client, h, "builder_set_trigger_external", id=json.loads(text)["id"], external=True
    )
    assert err
