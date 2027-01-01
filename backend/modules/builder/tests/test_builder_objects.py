# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import json

from modules import builder
from modules.agents import ResolvedAgentSpec
from modules.builder.tests.test_builder_resources import _call, _headers

TOOLS = [
    "builder_list_objects",
    "builder_get_object",
    "builder_create_object",
    "builder_update_object",
]
SPEC = {
    "name": "Klient",
    "fields": [{"label": "Nazwa firmy", "required": True}, {"label": "Obrót", "type": "number"}],
}


def test_objects_scope_adds_tools():
    got = set(builder.tools_for(ResolvedAgentSpec(name="Bud", builder=["objects"])))
    assert set(TOOLS) | {"builder_get_schema"} <= got


async def test_agent_creates_lists_and_updates_object(client, container):
    h = await _headers(container, client)
    err, text = await _call(client, h, "builder_create_object", spec=SPEC)
    assert not err, text
    out = json.loads(text)
    assert out["link"] == f"/config/objects/{out['id']}"
    assert [f["key"] for f in out["fields"]] == ["nazwa_firmy", "obrot"]
    err, text = await _call(client, h, "builder_list_objects")
    assert not err and json.loads(text)["total"] == 1
    spec = {**SPEC, "fields": [*SPEC["fields"], {"label": "Miasto"}]}
    err, text = await _call(client, h, "builder_update_object", id=out["id"], spec=spec)
    assert not err and json.loads(text)["has_unpublished_changes"] is True
    err, text = await _call(client, h, "builder_publish_object", id=out["id"], note="z miastem")
    assert not err and json.loads(text)["published_version"] == 1
    err, text = await _call(client, h, "builder_get_object", id=out["id"])
    assert not err and len(json.loads(text)["fields"]) == 3


async def test_agent_turns_object_api_on(client, container):
    h = await _headers(container, client)
    err, text = await _call(client, h, "builder_create_object", spec=SPEC)
    oid = json.loads(text)["id"]
    err, text = await _call(client, h, "builder_set_object_api", id=oid, enabled=True)
    assert not err and json.loads(text)["api_enabled"] is True, text
    assert json.loads(text)["records_path"].endswith("/records")
    err, text = await _call(client, h, "builder_get_object", id=oid)
    assert json.loads(text)["api_enabled"] is True
    err, text = await _call(client, h, "builder_set_object_api", id=oid, enabled="tak")
    assert err and "enabled" in text


async def test_object_errors_explain_fields_and_executor_is_forbidden(client, container):
    h = await _headers(container, client)
    bad = {"name": "Zly", "fields": [{"label": "Wybór", "type": "choice"}]}
    err, text = await _call(client, h, "builder_create_object", spec=bad)
    assert err and "fields.0" in text
    h = await _headers(container, client, role="executor")
    err, text = await _call(client, h, "builder_create_object", spec=SPEC)
    assert err and "object.manage" in text


async def test_agent_saves_and_queries_records(client, container):
    h = await _headers(container, client)
    err, text = await _call(client, h, "builder_create_object", spec=SPEC)
    oid = json.loads(text)["id"]
    err, text = await _call(
        client, h, "builder_save_record", id=oid, data={"nazwa_firmy": "Acme", "obrot": 5}
    )
    assert err and "nie jest opublikowany" in text  # szkic nie przyjmuje rekordów
    err, text = await _call(client, h, "builder_publish_object", id=oid)
    assert not err, text
    err, text = await _call(
        client, h, "builder_save_record", id=oid, data={"nazwa_firmy": "Acme", "obrot": 5}
    )
    assert not err, text
    rid = json.loads(text)["id"]
    err, text = await _call(
        client, h, "builder_save_record", id=oid, record_id=rid, data={"obrot": 9}
    )
    assert not err and json.loads(text)["data"]["obrot"] == 9
    err, text = await _call(
        client,
        h,
        "builder_query_records",
        id=oid,
        filters=[{"field": "obrot", "op": "gte", "value": 9}],
    )
    out = json.loads(text)
    assert not err and out["total"] == 1 and out["items"][0]["nazwa_firmy"] == "Acme"
    tree = {
        "op": "or",
        "items": [
            {"field": "obrot", "op": "lt", "value": 0},
            {"op": "and", "items": [{"field": "nazwa_firmy", "op": "contains", "value": "acm"}]},
        ],
    }
    err, text = await _call(client, h, "builder_query_records", id=oid, filters=tree)
    assert not err and json.loads(text)["total"] == 1, text
    err, text = await _call(client, h, "builder_record_access", id=oid, record_id=rid)
    out = json.loads(text)
    assert not err and out["total"] >= 2 and {e["target_id"] for e in out["items"]} == {rid}
    err, text = await _call(client, h, "builder_record_access", id=oid, record_id="brak")
    assert err
    err, text = await _call(client, h, "builder_save_record", id=oid, data={"obrot": "abc"})
    assert err and "obrot" in text
    err, text = await _call(
        client,
        h,
        "builder_query_records",
        id=oid,
        filters=[{"field": "zly", "op": "eq", "value": 1}],
    )
    assert err and "zly" in text


def test_process_schema_documents_object_steps():
    out = builder.schema_for("process")
    assert "object_save" in json.dumps(out["example"], ensure_ascii=False)
    text = json.dumps(out, ensure_ascii=False)
    assert "param_prompt" in text and "param_map" in text and '"process"' in text
    assert "error_handling" in text and '"or"' in text


async def test_agent_builds_page_on_objects(client, container):
    h = await _headers(container, client)
    err, text = await _call(client, h, "builder_create_object", spec=SPEC)
    oid = json.loads(text)["id"]
    spec = {
        "name": "Raport",
        "components": [
            {"id": "liczba", "type": "kpi", "object_id": oid, "metric": "count"},
            {"id": "wykres", "type": "chart", "object_id": oid, "group_by": "obrot"},
        ],
    }
    err, text = await _call(client, h, "builder_create_page", spec=spec)
    out = json.loads(text)
    assert (
        not err
        and out["components"] == ["liczba", "wykres"]
        and out["link"] == f"/pages/{out['id']}"
    )
    spec["components"].append(
        {"id": "tab", "type": "table", "object_id": oid, "columns": ["nie_ma"]}
    )
    err, text = await _call(client, h, "builder_update_page", id=out["id"], spec=spec)
    assert err and "nie_ma" in text
    err, text = await _call(client, h, "builder_list_pages")
    assert not err and json.loads(text)["total"] == 1
    err, text = await _call(client, h, "builder_get_page", id=out["id"])
    assert not err and json.loads(text)["published_version"] is None
    err, text = await _call(client, h, "builder_publish_page", id=out["id"])
    assert not err and json.loads(text)["published_version"] == 1


def test_page_scope_and_schema():
    assert "builder_create_page" in builder.tools_for(
        ResolvedAgentSpec(name="Bud", builder=["pages"])
    )
    out = builder.schema_for("page")
    assert out["schema"]["properties"]["components"] and out["example"]["components"]
    # zegar i rozbudowane wykresy: pola w schemacie, opis w uwadze i przykład
    text = json.dumps(out, ensure_ascii=False)
    for key in ("clock_style", "timezone", "series_by", "stack", "date_unit", "number_format"):
        assert key in text
    assert any(c["type"] == "clock" for c in out["example"]["components"])
    for key in ("start_field", "end_field", "color_field", "detail_columns", "show_now"):
        assert key in text
    assert any(c["type"] == "timeline" for c in out["example"]["components"])
    # chat z agentem, formularz rekordu i układy rekordu
    for key in ("agent_id", "greeting", "show_history", "form_mode", "submit_label", "layout"):
        assert key in text
    assert {"chat", "form"} <= {c["type"] for c in out["example"]["components"]}
    obj = json.dumps(builder.schema_for("object"), ensure_ascii=False)
    assert "layouts" in obj and "uklady_rekordu" in obj


async def test_builder_schemas_describe_process_service_and_page_features(client, container):
    from modules import identity, mcp_gateway
    from modules.builder.tests.test_builder_resources import TOOLS as ALL

    async with container.db.sessionmaker() as s:
        uid = (await identity.resolve_principal(s)).user_id
        token = await mcp_gateway.issue(
            s,
            tools=[],
            builtins=[*ALL, "builder_get_schema"],
            run_id="r",
            agent_id="a",
            user_id=uid,
        )
        await s.commit()
    h = {"Authorization": f"Bearer {token}"}
    for kind, needle in (
        ("process", "publish"),
        ("process", "record_keys"),
        ("process", "abpm-data"),
        ("service_operation", "mock_examples"),
        ("page", "retry_field"),
    ):
        err, text = await _call(client, h, "builder_get_schema", kind=kind)
        assert not err and needle in text, (kind, needle)


async def test_agent_saves_list_view_and_gets_errors_for_unknown_columns(client, container):
    h = await _headers(container, client)
    err, text = await _call(client, h, "builder_create_object", spec=SPEC)
    oid = json.loads(text)["id"]
    await _call(client, h, "builder_publish_object", id=oid)
    view = {"name": "Nazwy", "columns": ["nazwa_firmy"], "run_action": False}
    err, text = await _call(client, h, "builder_save_view", id=oid, spec=view)
    assert not err, text
    saved = json.loads(text)
    assert saved["link"] == f"/config/objects/{oid}/data?view={saved['id']}"
    err, text = await _call(client, h, "builder_list_views", id=oid)
    assert not err and [v["name"] for v in json.loads(text)["items"]] == ["Nazwy"]
    bad = {**view, "name": "Inne", "columns": ["brak"]}
    err, text = await _call(client, h, "builder_save_view", id=oid, spec=bad)
    assert err and "brak" in text


async def test_agent_adds_related_list(client, container):
    h = await _headers(container, client)
    err, text = await _call(client, h, "builder_create_object", spec=SPEC)
    parent = json.loads(text)["id"]
    await _call(client, h, "builder_publish_object", id=parent)
    fields = [
        {"label": "Numer", "type": "text"},
        {"label": "Klient", "type": "reference", "ref_object": parent},
    ]
    spec = {"name": "Zamówienie", "fields": fields}
    err, text = await _call(client, h, "builder_create_object", spec=spec)
    assert not err, text
    child = json.loads(text)["id"]
    await _call(client, h, "builder_publish_object", id=child)
    related = {
        "name": "Zamówienia",
        "child_object_id": child,
        "field": "klient",
        "columns": [{"field": "numer", "link": True}],
    }
    err, text = await _call(client, h, "builder_save_related_list", id=parent, spec=related)
    assert not err, text
    assert json.loads(text)["link"] == f"/config/objects/{parent}/data"
    err, text = await _call(client, h, "builder_list_related_lists", id=parent)
    found = json.loads(text)
    assert [v["name"] for v in found["items"]] == ["Zamówienia"]
    assert [(c["object_id"], c["field"]) for c in found["candidates"]] == [(child, "klient")]


async def test_agent_used_by_page_chat_is_reported_as_in_use(client, container):
    from modules.builder.dependents import users_of

    agent = (await client.post("/api/agents", json={"name": "Doradca stron"})).json()["id"]
    page = {"name": "Pomoc", "components": [{"id": "c", "type": "chat", "agent_id": agent}]}
    assert (await client.post("/api/pages", json=page)).status_code == 201
    async with container.db.sessionmaker() as s:
        assert await users_of(s, "agent", agent) == ["strona „Pomoc”"]


async def test_agent_saves_record_trigger(client, container):
    h = await _headers(container, client)
    err, text = await _call(client, h, "builder_create_object", spec=SPEC)
    oid = json.loads(text)["id"]
    await _call(client, h, "builder_publish_object", id=oid)
    spec = {
        "label": "Powitanie",
        "event": "both",
        "process_id": "nie-ma",
        "params": [{"key": "klient", "source": "record"}],
    }
    err, text = await _call(client, h, "builder_save_record_trigger", id=oid, spec=spec)
    assert err and "Proces nie istnieje" in text
    err, text = await _call(
        client, h, "builder_save_record_trigger", id=oid, spec={**spec, "enabled": False}
    )
    assert not err, text
    saved = json.loads(text)
    assert saved["link"] == f"/config/objects/{oid}/record-triggers/{saved['id']}"
    assert saved["enabled"] is False and saved["problems"]
    err, text = await _call(client, h, "builder_list_record_triggers", id=oid)
    assert not err and [t["label"] for t in json.loads(text)["items"]] == ["Powitanie"]


async def test_agent_builds_a_website_page(client, container):
    h = await _headers(container, client)
    cards = {"id": "kafle", "type": "cards", "items": [{"title": "Szybko"}]}
    components = [
        {"id": "menu", "type": "navbar", "items": [{"title": "O nas", "link": "#o-nas"}]},
        {"id": "s", "type": "section", "title": "O nas", "anchor": "o-nas", "background": "soft"},
        cards,
        {"id": "faq", "type": "faq", "items": [{"title": "Ile?", "text": "Tyle."}]},
        {"id": "stopka", "type": "footer", "note": "© Firma"},
    ]
    spec = {"name": "Wizytówka", "components": components}
    err, text = await _call(client, h, "builder_create_page", spec=spec)
    assert not err, text
    pid = json.loads(text)["id"]
    cards["items"] = [{"title": "x", "link": "javascript:1"}]
    err, text = await _call(client, h, "builder_update_page", id=pid, spec=spec)
    assert err and "Link" in text
    schema = json.dumps(builder.schema_for("page"), ensure_ascii=False)
    for key in ("navbar", "hero", "cards", "faq", "footer", "background", "anchor"):
        assert key in schema


async def test_agent_sets_picklist_flow_and_validation_rules(client, container):
    h = await _headers(container, client)
    spec = {
        "name": "Zgłoszenie",
        "fields": [
            {
                "label": "Status",
                "type": "choice",
                "options": [{"label": "Nowe"}, {"label": "Gotowe"}],
                "transitions": {"edges": [{"source": "Nowe", "target": "Gotowe"}]},
            }
        ],
        "rules": [{"name": "Stop", "formula": 'status == "gotowe"', "message": "Nie."}],
    }
    err, text = await _call(client, h, "builder_create_object", spec=spec)
    assert not err, text
    out = json.loads(text)
    err, text = await _call(client, h, "builder_get_object", id=out["id"])
    got = json.loads(text)
    assert got["fields"][0]["transitions"]["edges"] == [{"source": "nowe", "target": "gotowe"}]
    # odesłana definicja z dopiskiem ``problem`` przy regule zapisuje się bez błędu
    again = {"name": got["name"], "fields": got["fields"], "rules": got["rules"]}
    err, text = await _call(client, h, "builder_update_object", id=out["id"], spec=again)
    assert not err, text
