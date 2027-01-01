# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from sqlalchemy import select

from modules.audit import AuditLog
from modules.identity import principal_for
from modules.identity.models import User
from modules.runtime import ClaudeCliRuntime

FAKE_CLI = Path(__file__).parents[2] / "runtime" / "tests" / "fake_claude.py"

CLIENT = {
    "name": "Klient",
    "fields": [
        {"label": "Nazwa firmy", "type": "text", "required": True, "unique": True},
        {"label": "Segment", "type": "choice", "options": ["A", "B"]},
        {"label": "Obrót", "type": "number"},
        {"label": "Od", "type": "date"},
    ],
}
ORDER = {
    "name": "Zamówienie",
    "fields": [
        {"label": "Firma", "type": "text"},
        {"label": "Kwota", "type": "number"},
    ],
}
ROWS = [
    ("Acme", "A", 100, "2026-01-10"),
    ("Beta", "A", 50, "2026-01-20"),
    ("Gamma", "B", 30, "2026-02-05"),
]


@pytest.fixture
async def world(client):
    ids: dict[str, str] = {}
    for key, spec in (("client", CLIENT), ("order", ORDER)):
        r = await client.post("/api/objects", json=spec)
        assert r.status_code == 201, r.text
        ids[key] = r.json()["id"]
    for name, seg, turnover, since in ROWS:
        await client.post(
            f"/api/objects/{ids['client']}/records",
            json={"data": {"nazwa_firmy": name, "segment": seg, "obrot": turnover, "od": since}},
        )
    for firma, amount in (("Acme", 10), ("Acme", 20), ("Beta", 5)):
        await client.post(
            f"/api/objects/{ids['order']}/records", json={"data": {"firma": firma, "kwota": amount}}
        )
    return ids


def _page(ids: dict[str, str], **extra) -> dict:
    return {
        "name": "Raport klientów",
        "components": [
            {
                "id": "wybor",
                "type": "filter",
                "object_id": ids["client"],
                "param": "firma",
                "field": "nazwa_firmy",
            },
            {
                "id": "liczba",
                "type": "kpi",
                "object_id": ids["client"],
                "metric": "count",
                "title": "Klienci",
            },
            {
                "id": "suma",
                "type": "kpi",
                "object_id": ids["client"],
                "metric": "sum",
                "field": "obrot",
                "filters": [{"field": "segment", "op": "eq", "value": "A"}],
            },
            {
                "id": "wykres",
                "type": "chart",
                "object_id": ids["client"],
                "chart": "bar",
                "group_by": "segment",
                "metric": "sum",
                "field": "obrot",
            },
            {
                "id": "tabela",
                "type": "table",
                "object_id": ids["client"],
                "columns": ["nazwa_firmy", "obrot"],
                "sort": "obrot",
                "desc": True,
                "limit": 2,
            },
            {
                "id": "karta",
                "type": "record",
                "object_id": ids["client"],
                "param": "firma",
                "key_field": "nazwa_firmy",
                "columns": ["nazwa_firmy", "segment"],
                "related": [
                    {
                        "object_id": ids["order"],
                        "match_field": "firma",
                        "source_field": "nazwa_firmy",
                    }
                ],
            },
            {"id": "opis", "type": "markdown", "text": "## Uwagi"},
        ],
        **extra,
    }


async def _create(client, ids, **extra) -> dict:
    r = await client.post("/api/pages", json=_page(ids, **extra))
    assert r.status_code == 201, r.text
    return r.json()


async def _data(client, page_id: str, cid: str, params: dict | None = None):
    q = {"params": json.dumps(params)} if params else {}
    return await client.get(f"/api/pages/{page_id}/components/{cid}/data", params=q)


async def test_component_data_is_aggregated_on_server(client, world):
    page = await _create(client, world)
    pid = page["id"]
    assert (await _data(client, pid, "liczba")).json() == {
        "value": 3,
        "metric": "count",
        "count": 3,
    }
    assert (await _data(client, pid, "suma")).json()["value"] == 150
    chart = (await _data(client, pid, "wykres")).json()
    assert chart["kind"] == "bar" and chart["points"] == [
        {"label": "A", "value": 150},
        {"label": "B", "value": 30},
    ]
    table = (await _data(client, pid, "tabela")).json()
    assert [r["nazwa_firmy"] for r in table["rows"]] == ["Acme", "Beta"] and table["total"] == 3
    assert [c["label"] for c in table["columns"]] == ["Nazwa firmy", "Obrót"]
    assert "segment" not in table["rows"][0]  # tylko pola z konfiguracji
    options = (await _data(client, pid, "wybor")).json()
    assert options == {"param": "firma", "options": ["Acme", "Beta", "Gamma"], "labels": {}}


async def test_customer_360_record_with_related_objects(client, world):
    page = await _create(client, world)
    assert (await _data(client, page["id"], "karta")).json() == {"empty": True}
    card = (await _data(client, page["id"], "karta", {"firma": "Acme"})).json()
    assert [(f["label"], f["value"]) for f in card["fields"]] == [
        ("Nazwa firmy", "Acme"),
        ("Segment", "A"),
    ]
    # bez zapisanego układu: jedna sekcja bez nagłówka, dwie kolumny
    assert card["sections"] == [{"title": "", "columns": 2, "keys": ["nazwa_firmy", "segment"]}]
    [orders] = card["related"]
    assert orders["title"] == "Zamówienie" and orders["total"] == 2
    assert sorted(r["kwota"] for r in orders["rows"]) == [10, 20]
    missing = (await _data(client, page["id"], "karta", {"firma": "Nie ma"})).json()
    assert missing == {"empty": True, "missing": True}


async def test_page_filter_param_narrows_components(client, world):
    spec = _page(world)
    spec["components"][1]["filters"] = [
        {"field": "nazwa_firmy", "op": "eq", "value": "param:firma"}
    ]
    page = (await client.post("/api/pages", json=spec)).json()
    assert (await _data(client, page["id"], "liczba")).json()[
        "value"
    ] == 3  # bez wyboru filtr nie działa
    assert (await _data(client, page["id"], "liczba", {"firma": "Beta"})).json()["value"] == 1


async def test_month_grouping_for_line_chart(client, world):
    spec = _page(world)
    spec["components"] = [
        {
            "id": "linia",
            "type": "chart",
            "chart": "line",
            "object_id": world["client"],
            "group_by": "od",
            "by_month": True,
        }
    ]
    page = (await client.post("/api/pages", json=spec)).json()
    points = (await _data(client, page["id"], "linia")).json()["points"]
    assert points == [{"label": "2026-01", "value": 2}, {"label": "2026-02", "value": 1}]


async def test_spec_validation_and_missing_references(client, world):
    bad = {
        "name": "Zła",
        "components": [{"id": "k", "type": "kpi", "object_id": world["client"], "metric": "sum"}],
    }
    assert (await client.post("/api/pages", json=bad)).status_code == 422
    bad = {"name": "Zła", "components": [{"id": "t", "type": "table"}]}
    assert (await client.post("/api/pages", json=bad)).status_code == 422
    ghost = {
        "name": "Zła",
        "components": [
            {"id": "t", "type": "table", "object_id": world["client"], "columns": ["nie_ma"]}
        ],
    }
    r = await client.post("/api/pages", json=ghost)
    assert r.status_code == 422 and r.json()["error"]["issues"][0]["code"] == "pages.field_missing"
    gone = {"name": "Zła", "components": [{"id": "t", "type": "table", "object_id": "nie-ma"}]}
    assert (await client.post("/api/pages", json=gone)).json()["error"]["issues"][0][
        "code"
    ] == "pages.object_missing"


async def test_update_versions_and_delete(client, world):
    page = await _create(client, world)
    spec = _page(world)
    spec["components"] = spec["components"][:2]
    r = await client.put(f"/api/pages/{page['id']}", json=spec)
    assert r.status_code == 200 and r.json()["version"] == 1
    versions = (await client.get(f"/api/pages/{page['id']}/versions")).json()["items"]
    assert [v["version"] for v in versions] == [2, 1]
    assert (await client.delete(f"/api/pages/{page['id']}")).status_code == 204
    actions = [e["action"] for e in (await client.get("/api/audit?limit=100")).json()["items"]]
    assert {"page.create", "page.update", "page.delete"} <= set(actions)


async def _act_as(client, container, user_id: str) -> None:
    async with container.db.sessionmaker() as s:
        user = await s.get(User, user_id)
        assert user is not None
        client._transport.app.state.identity_stub_principal = await principal_for(s, user)


async def test_sharing_gives_access_to_page_and_data_only_to_chosen_users(client, container, world):
    page = await _create(client, world)
    ola = (await client.post("/api/users", json={"username": "ola", "roles": ["executor"]})).json()
    ewa = (await client.post("/api/users", json={"username": "ewa", "roles": ["executor"]})).json()
    admin_shares = await client.put(
        f"/api/pages/{page['id']}/shares", json={"users": [ola["id"]], "roles": []}
    )
    assert admin_shares.status_code == 200 and admin_shares.json()["users"] == [ola["id"]]
    assert (
        await client.put(f"/api/pages/{page['id']}/shares", json={"users": ["zly"], "roles": []})
    ).status_code == 422

    await _act_as(client, container, ola["id"])
    listed = (await client.get("/api/pages")).json()
    assert [p["name"] for p in listed["items"]] == ["Raport klientów"]
    assert (await client.get(f"/api/pages/{page['id']}")).json()["can_edit"] is False
    assert (await _data(client, page["id"], "liczba")).json()["value"] == 3
    # udostępnienie strony nie daje dostępu do obiektów ani do edycji
    assert (await client.get(f"/api/objects/{world['client']}/records")).status_code == 403
    assert (await client.put(f"/api/pages/{page['id']}", json=_page(world))).status_code == 403
    assert (
        await client.put(f"/api/pages/{page['id']}/shares", json={"users": [], "roles": []})
    ).status_code == 403

    await _act_as(client, container, ewa["id"])
    assert (await client.get("/api/pages")).json()["items"] == []
    assert (await client.get(f"/api/pages/{page['id']}")).status_code == 404
    denied = await _data(client, page["id"], "liczba")
    assert denied.status_code == 404 and "value" not in denied.text


async def test_role_share_reaches_everyone_with_the_role(client, container, world):
    page = await _create(client, world)
    ola = (await client.post("/api/users", json={"username": "ola", "roles": ["auditor"]})).json()
    inna = (
        await client.post("/api/users", json={"username": "inna", "roles": ["executor"]})
    ).json()
    await client.put(f"/api/pages/{page['id']}/shares", json={"users": [], "roles": ["auditor"]})
    await _act_as(client, container, ola["id"])
    assert (await client.get(f"/api/pages/{page['id']}")).status_code == 200
    await _act_as(client, container, inna["id"])
    assert (await client.get(f"/api/pages/{page['id']}")).status_code == 404


async def test_export_import_roundtrip_between_instances_uses_object_keys(client, world):
    page = await _create(client, world)
    page_file = (await client.get(f"/api/pages/{page['id']}/export")).json()
    assert page_file["format"] == "abpm.page/1"
    assert all("object_key" in c for c in page_file["components"] if c.get("object_id"))
    client_file = (await client.get(f"/api/objects/{world['client']}/export")).json()
    order_file = (await client.get(f"/api/objects/{world['order']}/export")).json()
    assert client_file["format"] == "abpm.object/1" and client_file["key"] == "klient"
    # „druga instalacja”: usuwamy wszystko i importujemy z plików
    await client.delete(f"/api/pages/{page['id']}")
    for oid in world.values():
        await client.delete(f"/api/objects/{oid}")
    missing = await client.post("/api/pages/import", json=page_file)
    assert missing.status_code == 422
    assert missing.json()["error"]["issues"][0]["code"] == "pages.object_missing"
    for f in (client_file, order_file):
        assert (await client.post("/api/objects/import", json=f)).status_code == 201
    assert (await client.post("/api/objects/import", json=client_file)).status_code == 409
    ok = await client.post("/api/pages/import", json=page_file)
    assert ok.status_code == 201, ok.text
    assert len(ok.json()["components"]) == 7
    assert (await client.post("/api/pages/import", json={"format": "x"})).status_code == 422
    assert (await client.post("/api/objects/import", json={"format": "x"})).status_code == 422


async def test_sections_hold_components_in_columns_including_a_lone_right_column(client, world):
    spec = _page(world)
    spec["components"] = [
        {"id": "s1", "type": "section", "title": "Podsumowanie", "layout_columns": 3},
        {"id": "k1", "type": "kpi", "object_id": world["client"], "column": 2},
        {"id": "k2", "type": "kpi", "object_id": world["client"], "column": 2},
    ]
    r = await client.post("/api/pages", json=spec)
    assert r.status_code == 201, r.text
    comps = r.json()["components"]
    assert comps[0]["layout_columns"] == 3 and [c["column"] for c in comps[1:]] == [2, 2]
    # sekcja bez tytułu to znacznik „bez sekcji” (komponenty między sekcjami), więc jest dozwolona
    plain = {
        **spec,
        "name": "Inna",
        "components": [
            *spec["components"],
            {"id": "m", "type": "section", "title": ""},
            {"id": "k3", "type": "kpi", "object_id": world["client"]},
        ],
    }
    assert (await client.post("/api/pages", json=plain)).status_code == 201
    too_wide = {
        **spec,
        "name": "Trzecia",
        "components": [{"id": "s", "type": "section", "title": "A", "layout_columns": 5}],
    }
    assert (await client.post("/api/pages", json=too_wide)).status_code == 422
    bad_col = {
        **spec,
        "name": "Czwarta",
        "components": [{"id": "k", "type": "kpi", "object_id": world["client"], "column": 4}],
    }
    assert (await client.post("/api/pages", json=bad_col)).status_code == 422
    data = await _data(client, r.json()["id"], "s1")
    assert data.status_code == 200 and data.json() == {}


async def test_choice_fields_show_option_labels_but_filter_by_key(client):
    obj = (
        await client.post(
            "/api/objects",
            json={
                "name": "Zgłoszenie",
                "fields": [
                    {"label": "Tytuł"},
                    {
                        "label": "Priorytet",
                        "type": "choice",
                        "options": [{"label": "Bardzo wysoki"}, {"label": "Niski"}],
                        "filterable": True,
                    },
                    {
                        "label": "Tagi",
                        "type": "multi",
                        "options": [{"label": "Pilne sprawy"}, {"label": "Inne"}],
                    },
                ],
            },
        )
    ).json()
    assert [o["key"] for o in obj["fields"][1]["options"]] == ["bardzo_wysoki", "niski"]
    await client.post(
        f"/api/objects/{obj['id']}/records",
        json={"data": {"tytul": "A", "priorytet": "bardzo_wysoki", "tagi": ["pilne_sprawy"]}},
    )
    spec = {
        "name": "Zgłoszenia",
        "components": [
            {
                "id": "wybor",
                "type": "filter",
                "object_id": obj["id"],
                "param": "p",
                "field": "priorytet",
            },
            {
                "id": "lista",
                "type": "table",
                "object_id": obj["id"],
                "columns": ["tytul", "priorytet", "tagi"],
                "filters": [{"field": "priorytet", "op": "eq", "value": "param:p"}],
            },
            {"id": "wykres", "type": "chart", "object_id": obj["id"], "group_by": "priorytet"},
        ],
    }
    page = (await client.post("/api/pages", json=spec)).json()
    table = (await _data(client, page["id"], "lista")).json()
    assert table["rows"][0]["priorytet"] == "Bardzo wysoki" and table["rows"][0]["tagi"] == [
        "Pilne sprawy"
    ]
    assert (await _data(client, page["id"], "wykres")).json()["points"][0][
        "label"
    ] == "Bardzo wysoki"
    flt = (await _data(client, page["id"], "wybor")).json()
    assert flt["options"] == ["bardzo_wysoki"] and flt["labels"] == {
        "bardzo_wysoki": "Bardzo wysoki"
    }
    only = (await _data(client, page["id"], "lista", {"p": "bardzo_wysoki"})).json()
    assert only["total"] == 1
    none = (await _data(client, page["id"], "lista", {"p": "niski"})).json()
    assert none["total"] == 0


def test_record_sections_follow_object_layout():
    from modules.objects.models import ObjectDef
    from modules.pages.data import record_sections

    obj = ObjectDef(
        name="K",
        fields=[
            {"key": "a", "label": "A", "type": "text", "section": "Dane"},
            {"key": "b", "label": "B", "type": "text", "section": ""},
            {"key": "c", "label": "C", "type": "text", "section": "Kontakt"},
        ],
        sections=[
            {"title": "", "columns": 1},
            {"title": "Pusta", "columns": 2},
            {"title": "Kontakt", "columns": 3},
            {"title": "Dane", "columns": 2},
        ],
    )
    assert record_sections(obj, ["a", "b", "c"]) == [
        {"title": "", "columns": 1, "keys": ["b"]},
        {"title": "Kontakt", "columns": 3, "keys": ["c"]},
        {"title": "Dane", "columns": 2, "keys": ["a"]},
    ]
    assert [s["title"] for s in record_sections(obj, ["a"])] == ["Dane"]


async def test_table_pages_by_offset_and_filter_offers_values_of_many_fields(client, world):
    spec = _page(world)
    spec["components"][4]["paginate"] = True
    spec["components"][0]["columns"] = ["segment"]
    page = (await client.post("/api/pages", json=spec)).json()
    q = {"offset": 2}
    second = (await client.get(f"/api/pages/{page['id']}/components/tabela/data", params=q)).json()
    assert [r["nazwa_firmy"] for r in second["rows"]] == ["Gamma"] and second["offset"] == 2
    options = (await _data(client, page["id"], "wybor")).json()["options"]
    assert options == ["A", "Acme", "B", "Beta", "Gamma"]


async def test_image_component_needs_image_and_keeps_crop(client):
    base = {"name": "Z grafiką", "components": [{"id": "logo", "type": "image"}]}
    bad = await client.post("/api/pages", json=base)
    assert bad.status_code == 422 and "zdjęcie" in bad.text
    crop = {"x": 0.25, "y": 0.25, "w": 0.25, "h": 0.25}
    ok = await client.post(
        "/api/pages",
        json={
            **base,
            "components": [
                {"id": "logo", "type": "image", "image_id": "i1", "crop": crop, "width": 120}
            ],
        },
    )
    assert ok.status_code == 201, ok.text
    got = (await client.get(f"/api/pages/{ok.json()['id']}")).json()["components"][0]
    assert got["image_id"] == "i1" and got["crop"] == crop and got["width"] == 120
    outside = await client.post(
        "/api/pages",
        json={
            **base,
            "components": [
                {"id": "logo", "type": "image", "image_id": "i1", "crop": {"x": 0.9, "w": 0.5}}
            ],
        },
    )
    assert outside.status_code == 422


_CHARTS = iter(range(1000))


async def _chart_page(client, world, **chart) -> str:
    spec = {
        "name": f"Wykresy {next(_CHARTS)}",
        "components": [
            {"id": "w", "type": "chart", "object_id": world["client"], **chart},
        ],
    }
    r = await client.post("/api/pages", json=spec)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def test_chart_series_cumulative_and_date_units(client, world):
    pid = await _chart_page(
        client,
        world,
        chart="column",
        group_by="od",
        date_unit="month",
        series_by="segment",
        metric="sum",
        field="obrot",
        stack="stacked",
    )
    data = (await _data(client, pid, "w")).json()
    assert data["points"] == [
        {"label": "2026-01", "value": 150},
        {"label": "2026-02", "value": 30},
    ]
    assert data["series"] == [{"label": "A", "values": [150, 0]}, {"label": "B", "values": [0, 30]}]
    pid = await _chart_page(
        client,
        world,
        chart="area",
        group_by="od",
        date_unit="month",
        series_by="segment",
        cumulative=True,
    )
    data = (await _data(client, pid, "w")).json()
    assert [p["value"] for p in data["points"]] == [2, 3]
    assert data["series"] == [{"label": "A", "values": [2, 2]}, {"label": "B", "values": [0, 1]}]
    for unit, labels in (
        ("quarter", ["2026-Q1"]),
        ("week", ["2026-W02", "2026-W04", "2026-W06"]),
        ("year", ["2026"]),
    ):
        pid = await _chart_page(client, world, chart="line", group_by="od", date_unit=unit)
        assert [p["label"] for p in (await _data(client, pid, "w")).json()["points"]] == labels


async def test_chart_top_groups_with_others_and_order(client, world):
    common = {"group_by": "nazwa_firmy", "metric": "sum", "field": "obrot"}
    pid = await _chart_page(client, world, top=2, others=True, **common)
    assert (await _data(client, pid, "w")).json()["points"] == [
        {"label": "Acme", "value": 100},
        {"label": "Beta", "value": 50},
        {"label": "__other__", "value": 30},
    ]
    pid = await _chart_page(client, world, top=1, **common)
    assert [p["label"] for p in (await _data(client, pid, "w")).json()["points"]] == ["Acme"]
    pid = await _chart_page(client, world, order="label_desc", **common)
    labels = [p["label"] for p in (await _data(client, pid, "w")).json()["points"]]
    assert labels == ["Gamma", "Beta", "Acme"]
    # koło nie dzieli na serie
    pid = await _chart_page(client, world, chart="donut", series_by="segment", **common)
    assert (await _data(client, pid, "w")).json()["series"] == []
    bad = await client.post(
        "/api/pages",
        json={
            "name": "Zła",
            "components": [
                {
                    "id": "w",
                    "type": "chart",
                    "object_id": world["client"],
                    "group_by": "segment",
                    "series_by": "segment",
                }
            ],
        },
    )
    assert bad.status_code == 422


async def test_clock_component_needs_no_object_and_checks_timezone(client):
    clock = {
        "id": "zegar",
        "type": "clock",
        "clock_style": "analog",
        "timezone": "Europe/Warsaw",
        "hour12": True,
        "seconds": False,
        "show_date": False,
    }
    ok = await client.post("/api/pages", json={"name": "Z zegarem", "components": [clock]})
    assert ok.status_code == 201, ok.text
    got = (await client.get(f"/api/pages/{ok.json()['id']}")).json()["components"][0]
    assert (got["clock_style"], got["timezone"], got["hour12"], got["seconds"]) == (
        "analog",
        "Europe/Warsaw",
        True,
        False,
    )
    bad = await client.post(
        "/api/pages",
        json={"name": "Zły zegar", "components": [{**clock, "timezone": "../etc"}]},
    )
    assert bad.status_code == 422
    style = await client.post(
        "/api/pages",
        json={"name": "Zły zegar", "components": [{**clock, "clock_style": "wodny"}]},
    )
    assert style.status_code == 422


async def _timeline_page(client, world, **extra) -> str:
    spec = {
        "name": f"Oś czasu {next(_CHARTS)}",
        "components": [
            {
                "id": "os",
                "type": "timeline",
                "object_id": world["client"],
                "start_field": "od",
                **extra,
            }
        ],
    }
    r = await client.post("/api/pages", json=spec)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def test_timeline_returns_boxes_in_window_sorted_by_start(client, world):
    pid = await _timeline_page(
        client,
        world,
        color_field="segment",
        box=[{"key": "nazwa_firmy", "show_label": False}, {"key": "obrot", "label": "Kwota"}],
        filters={"op": "and", "items": [{"field": "obrot", "op": "gte", "value": 40}]},
    )
    data = (await _data(client, pid, "os")).json()
    assert [c["label"] for c in data["columns"]] == ["Nazwa firmy", "Kwota"]
    assert data["columns"][0]["show_label"] is False
    assert [(i["start"], i["values"]["nazwa_firmy"], i["color"]) for i in data["items"]] == [
        ("2026-01-10", "Acme", "A"),
        ("2026-01-20", "Beta", "A"),
    ]
    assert data["items"][0]["values"] == {"nazwa_firmy": "Acme", "obrot": 100}
    window = await client.get(
        f"/api/pages/{pid}/components/os/data",
        params={"window_from": "2026-01-15", "window_to": "2026-01-31T23:59"},
    )
    assert [i["values"]["nazwa_firmy"] for i in window.json()["items"]] == ["Beta"]
    bad = await client.get(f"/api/pages/{pid}/components/os/data", params={"window_from": "jutro"})
    assert bad.status_code == 422
    # limit przycina listę i zaznacza to w odpowiedzi
    pid = await _timeline_page(client, world, limit=1)
    data = (await _data(client, pid, "os")).json()
    assert (len(data["items"]), data["total"], data["truncated"]) == (1, 3, True)


async def test_timeline_needs_start_field_and_known_fields(client, world):
    base = {"id": "os", "type": "timeline", "object_id": world["client"]}
    for extra in ({}, {"start_field": "od", "end_field": "od"}):
        r = await client.post("/api/pages", json={"name": "Zła", "components": [{**base, **extra}]})
        assert r.status_code == 422
    ghost = {**base, "start_field": "od", "box": [{"key": "nie_ma"}]}
    r = await client.post("/api/pages", json={"name": "Zła", "components": [ghost]})
    assert r.status_code == 422 and r.json()["error"]["issues"][0]["code"] == "pages.field_missing"


async def test_timeline_record_detail_is_read_only_filtered_and_audited(client, container, world):
    pid = await _timeline_page(
        client,
        world,
        detail_columns=["nazwa_firmy", "segment", "obrot"],
        filters={"op": "and", "items": [{"field": "segment", "op": "eq", "value": "A"}]},
    )
    items = (await _data(client, pid, "os")).json()["items"]
    rid = items[0]["id"]
    r = await client.get(f"/api/pages/{pid}/components/os/records/{rid}")
    assert r.status_code == 200, r.text
    detail = r.json()
    assert detail["title"] == "Acme" and detail["object"] == "Klient"
    assert [(f["key"], f["value"]) for f in detail["fields"]] == [
        ("nazwa_firmy", "Acme"),
        ("segment", "A"),
        ("obrot", 100),
    ]
    assert detail["sections"] and detail["sections"][0]["keys"]
    # rekord spoza filtra komponentu nie otwiera się przez stronę
    records = (await client.get(f"/api/objects/{world['client']}/records")).json()["items"]
    gamma = next(x["id"] for x in records if x["data"]["nazwa_firmy"] == "Gamma")
    assert (await client.get(f"/api/pages/{pid}/components/os/records/{gamma}")).status_code == 404
    assert (
        await client.get(f"/api/pages/{pid}/components/nie_ma/records/{rid}")
    ).status_code == 404
    audit = (await client.get("/api/audit?limit=100")).json()["items"]
    assert any(e["action"] == "object_record.read" and e["target_id"] == rid for e in audit)

    # osoba z udostępnioną stroną widzi szczegóły bez dostępu do obiektu, inna nie
    ola = (await client.post("/api/users", json={"username": "ola", "roles": ["executor"]})).json()
    ewa = (await client.post("/api/users", json={"username": "ewa", "roles": ["executor"]})).json()
    await client.put(f"/api/pages/{pid}/shares", json={"users": [ola["id"]], "roles": []})
    await _act_as(client, container, ola["id"])
    ok = await client.get(f"/api/pages/{pid}/components/os/records/{rid}")
    assert ok.status_code == 200 and ok.json()["title"] == "Acme"
    await _act_as(client, container, ewa["id"])
    assert (await client.get(f"/api/pages/{pid}/components/os/records/{rid}")).status_code == 404


# ---------------------------------------------------------------- układy rekordu, formularz, chat z agentem

LAYOUTS = [
    {
        "name": "Krótki",
        "sections": [
            {"title": "Firma", "columns": 1, "fields": ["obrot", "nazwa_firmy"]},
            {"title": "Inne", "columns": 2, "fields": ["segment", "nazwa_firmy"]},
        ],
    },
    {"name": "Daty", "default": True, "sections": [{"title": "", "fields": ["od"]}]},
]


async def _with_layouts(client, world) -> None:
    spec = (await client.get(f"/api/objects/{world['client']}")).json()
    body = {"name": spec["name"], "fields": spec["fields"], "layouts": LAYOUTS}
    r = await client.put(f"/api/objects/{world['client']}", json=body)
    assert r.status_code == 200, r.text
    assert [(x["key"], x["default"]) for x in r.json()["layouts"]] == [
        ("krotki", False),
        ("daty", True),
    ]
    # pole w kilku sekcjach zostaje tylko w pierwszej
    assert r.json()["layouts"][0]["sections"][1]["fields"] == ["segment"]


async def test_object_layouts_validate_keys_names_and_one_default(client, world):
    spec = (await client.get(f"/api/objects/{world['client']}")).json()
    base = {"name": spec["name"], "fields": spec["fields"]}
    two = [{**x, "default": True} for x in LAYOUTS]
    assert (
        await client.put(f"/api/objects/{world['client']}", json={**base, "layouts": two})
    ).status_code == 422
    unknown = [{"name": "Zły", "sections": [{"fields": ["nie_ma"]}]}]
    r = await client.put(f"/api/objects/{world['client']}", json={**base, "layouts": unknown})
    assert r.status_code == 422 and "nie_ma" in r.text
    await _with_layouts(client, world)
    # zapis bez ``layouts`` ich nie zmienia, usunięte pole znika z układu
    fields = [f for f in spec["fields"] if f["key"] != "obrot"]
    r = await client.put(f"/api/objects/{world['client']}", json={**base, "fields": fields})
    assert r.status_code == 200
    assert r.json()["layouts"][0]["sections"][0]["fields"] == ["nazwa_firmy"]


async def test_record_and_timeline_use_chosen_or_default_layout(client, world):
    await _with_layouts(client, world)
    page = await _create(client, world)
    spec = _page(world)
    card = next(c for c in spec["components"] if c["id"] == "karta")
    card["columns"] = []
    card["layout"] = "krotki"
    r = await client.put(f"/api/pages/{page['id']}", json=spec)
    assert r.status_code == 200, r.text
    out = (await _data(client, page["id"], "karta", {"firma": "Acme"})).json()
    assert [f["key"] for f in out["fields"]] == ["obrot", "nazwa_firmy", "segment"]
    assert out["sections"] == [
        {"title": "Firma", "columns": 1, "keys": ["obrot", "nazwa_firmy"]},
        {"title": "Inne", "columns": 2, "keys": ["segment"]},
    ]
    # bez układu i bez wybranych pól: domyślny układ obiektu
    card["layout"] = ""
    await client.put(f"/api/pages/{page['id']}", json=spec)
    out = (await _data(client, page["id"], "karta", {"firma": "Acme"})).json()
    assert [f["key"] for f in out["fields"]] == ["od"]
    card["layout"] = "nie_ma"
    r = await client.put(f"/api/pages/{page['id']}", json=spec)
    assert r.status_code == 422 and r.json()["error"]["issues"][0]["code"] == "pages.layout_missing"

    pid = await _timeline_page(client, world, layout="krotki")
    rid = (await _data(client, pid, "os")).json()["items"][0]["id"]
    detail = (await client.get(f"/api/pages/{pid}/components/os/records/{rid}")).json()
    assert [s["title"] for s in detail["sections"]] == ["Firma", "Inne"]


async def test_object_layout_condition_picks_layout_for_record(client, world):
    """Układ z warunkiem wygrywa z domyślnym dla rekordów, które go spełniają; wskazany kluczem nie zależy od warunku."""
    base = f"/api/objects/{world['client']}"
    when = {"op": "and", "items": [{"field": "obrot", "op": "gt", "value": "5"}]}
    layouts = [
        {"name": "Duzi", "when": when, "sections": [{"fields": ["obrot"]}]},
        {"name": "Zwykly", "default": True, "sections": [{"fields": ["nazwa_firmy"]}]},
    ]
    r = await client.put(f"{base}/layouts", json={"layouts": layouts})
    assert r.status_code == 200, r.text
    assert r.json()["layouts"][0]["when"] == when

    page = await _create(client, world)
    spec = _page(world)
    card = next(c for c in spec["components"] if c["id"] == "karta")
    card["columns"] = []
    assert (await client.put(f"/api/pages/{page['id']}", json=spec)).status_code == 200
    out = (await _data(client, page["id"], "karta", {"firma": "Acme"})).json()
    assert [f["key"] for f in out["fields"]] == ["obrot"]
    layouts[0]["when"] = {"op": "and", "items": [{"field": "obrot", "op": "lt", "value": "0"}]}
    assert (await client.put(f"{base}/layouts", json={"layouts": layouts})).status_code == 200
    out = (await _data(client, page["id"], "karta", {"firma": "Acme"})).json()
    assert [f["key"] for f in out["fields"]] == ["nazwa_firmy"]

    bad = [{**layouts[0], "when": {"items": [{"field": "nie_ma", "value": 1}]}}]
    r = await client.put(f"{base}/layouts", json={"layouts": bad})
    assert r.status_code == 422 and "nie_ma" in r.text

    # usunięte pole wyłącza warunek w całości, zamiast go poluzować
    obj = (await client.get(base)).json()
    fields = [f for f in obj["fields"] if f["key"] != "obrot"]
    r = await client.put(base, json={"name": obj["name"], "fields": fields})
    assert r.status_code == 200, r.text
    assert r.json()["layouts"][0]["when"]["items"] == []


async def _form_page(client, world, **extra) -> str:
    spec = {
        "name": f"Formularz {next(_CHARTS)}",
        "components": [{"id": "f", "type": "form", "object_id": world["client"], **extra}],
    }
    r = await client.post("/api/pages", json=spec)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def test_form_creates_record_with_validation_and_audit(client, container, world):
    pid = await _form_page(client, world, columns=["segment", "obrot"], submit_label="Dodaj")
    view = (await client.get(f"/api/pages/{pid}/components/f/form")).json()
    # wymagane pole spoza wyboru dochodzi przy tworzeniu
    assert [f["key"] for f in view["fields"]] == ["segment", "obrot", "nazwa_firmy"]
    assert view["mode"] == "create" and view["values"] == {}
    bad = await client.post(f"/api/pages/{pid}/components/f/form", json={"data": {"obrot": 5}})
    assert bad.status_code == 422
    alien = await client.post(
        f"/api/pages/{pid}/components/f/form",
        json={"data": {"nazwa_firmy": "X", "od": "2026-01-01"}},
    )
    assert alien.status_code == 422 and "pages.form_field" in alien.text
    ola = (await client.post("/api/users", json={"username": "ola", "roles": ["executor"]})).json()
    ewa = (await client.post("/api/users", json={"username": "ewa", "roles": ["executor"]})).json()
    await client.put(f"/api/pages/{pid}/shares", json={"users": [ola["id"]], "roles": []})
    await _act_as(client, container, ola["id"])
    ok = await client.post(
        f"/api/pages/{pid}/components/f/form",
        json={"data": {"nazwa_firmy": "Delta", "segment": "B", "obrot": "7"}},
    )
    assert ok.status_code == 201, ok.text
    dup = await client.post(
        f"/api/pages/{pid}/components/f/form", json={"data": {"nazwa_firmy": "Delta"}}
    )
    assert dup.status_code in (409, 422)  # pole unikalne
    # edycja w formularzu tworzenia jest zablokowana
    assert (
        await client.put(f"/api/pages/{pid}/components/f/form/{ok.json()['id']}", json={"data": {}})
    ).status_code == 409
    await _act_as(client, container, ewa["id"])
    assert (
        await client.post(
            f"/api/pages/{pid}/components/f/form", json={"data": {"nazwa_firmy": "E"}}
        )
    ).status_code == 404
    async with container.db.sessionmaker() as s:
        rows = await s.scalars(select(AuditLog).where(AuditLog.action == "object_record.create"))
        assert any(r.actor_id == ola["id"] for r in rows)


async def test_form_edits_only_records_matching_filter(client, container, world):
    seg_a = {"op": "and", "items": [{"field": "segment", "op": "eq", "value": "A"}]}
    pid = await _form_page(client, world, form_mode="edit", columns=["obrot"], filters=seg_a)
    view = (await client.get(f"/api/pages/{pid}/components/f/form")).json()
    assert view["pick"] is True and view["record_id"] is None
    picked = (await client.get(f"/api/pages/{pid}/components/f/form/records")).json()
    assert [x["name"] for x in picked["items"]] == ["Acme", "Beta"] and picked["total"] == 2
    found = (await client.get(f"/api/pages/{pid}/components/f/form/records?q=bet")).json()
    assert [x["name"] for x in found["items"]] == ["Beta"]
    beta = found["items"][0]["id"]
    view = (await client.get(f"/api/pages/{pid}/components/f/form?record_id={beta}")).json()
    assert view["values"] == {"obrot": 50} and view["title"] == "Beta"
    r = await client.put(f"/api/pages/{pid}/components/f/form/{beta}", json={"data": {"obrot": 55}})
    assert r.status_code == 200, r.text
    rec = (await client.get(f"/api/objects/{world['client']}/records/{beta}")).json()
    assert rec["data"]["obrot"] == 55 and rec["data"]["nazwa_firmy"] == "Beta"
    records = (await client.get(f"/api/objects/{world['client']}/records")).json()["items"]
    gamma = next(x["id"] for x in records if x["data"]["nazwa_firmy"] == "Gamma")
    assert (
        await client.put(f"/api/pages/{pid}/components/f/form/{gamma}", json={"data": {"obrot": 1}})
    ).status_code == 404
    assert (
        await client.put(
            f"/api/pages/{pid}/components/f/form/{beta}", json={"data": {"segment": "B"}}
        )
    ).status_code == 422


async def test_form_record_search_is_paged_and_create_has_no_filters(client, world):
    either = {
        "op": "or",
        "items": [
            {"field": "segment", "op": "eq", "value": "A"},
            {"field": "nazwa_firmy", "op": "eq", "value": "Gamma"},
        ],
    }
    pid = await _form_page(client, world, form_mode="edit", filters=either)
    url = f"/api/pages/{pid}/components/f/form/records"
    second = (await client.get(f"{url}?limit=1&offset=1")).json()
    assert [x["name"] for x in second["items"]] == ["Beta"] and second["total"] == 3
    found = (await client.get(f"{url}?q=GAM")).json()
    assert [x["name"] for x in found["items"]] == ["Gamma"] and found["total"] == 1
    created = await _form_page(client, world, filters=either)
    spec = (await client.get(f"/api/pages/{created}")).json()
    assert spec["components"][0]["filters"]["items"] == []


async def test_form_edit_from_page_filter_param(client, world):
    spec = {
        "name": "Edycja z filtra",
        "components": [
            {
                "id": "wybor",
                "type": "filter",
                "object_id": world["client"],
                "param": "firma",
                "field": "nazwa_firmy",
            },
            {
                "id": "f",
                "type": "form",
                "object_id": world["client"],
                "form_mode": "edit",
                "param": "firma",
                "key_field": "nazwa_firmy",
                "columns": ["obrot"],
            },
        ],
    }
    pid = (await client.post("/api/pages", json=spec)).json()["id"]
    empty = (await client.get(f"/api/pages/{pid}/components/f/form")).json()
    assert empty["empty"] is True and empty["missing"] is False
    q = {"params": json.dumps({"firma": "Acme"})}
    view = (await client.get(f"/api/pages/{pid}/components/f/form", params=q)).json()
    assert view["pick"] is False and view["values"] == {"obrot": 100}
    acme = view["record_id"]
    r = await client.put(
        f"/api/pages/{pid}/components/f/form/{acme}", params=q, json={"data": {"obrot": 1}}
    )
    assert r.status_code == 200
    other = {"params": json.dumps({"firma": "Beta"})}
    assert (
        await client.put(
            f"/api/pages/{pid}/components/f/form/{acme}", params=other, json={"data": {"obrot": 2}}
        )
    ).status_code == 404


async def test_form_own_layout_texts_and_saved_fields(client, world):
    sections = [
        {
            "title": "",
            "columns": 3,
            "fields": [{"key": "obrot", "label": "Ile", "help": "W tysiącach"}],
        },
        {"title": "", "columns": 1, "fields": [{"key": "segment"}]},
    ]
    pid = await _form_page(client, world, sections=sections, columns=["od"])
    view = (await client.get(f"/api/pages/{pid}/components/f/form?draft=true")).json()
    # wymagane pole spoza układu dochodzi na końcu, sekcje bez tytułu nie zlewają się w jedną
    assert [f["key"] for f in view["fields"]] == ["obrot", "segment", "nazwa_firmy"]
    assert view["fields"][0]["label"] == "Ile" and view["fields"][0]["own_label"] is True
    assert view["fields"][0]["help"] == "W tysiącach"
    assert [x["columns"] for x in view["sections"]] == [3, 1, 2]
    assert len({x["title"] for x in view["sections"]}) == 3
    assert [f["section"] for f in view["fields"]] == [x["title"] for x in view["sections"]]
    page = (await client.get(f"/api/pages/{pid}?draft=true")).json()
    assert page["components"][0]["columns"] == []
    bad = {
        "name": "Zły układ",
        "components": [
            {
                "id": "f",
                "type": "form",
                "object_id": world["client"],
                "sections": [{"fields": [{"key": "nie_ma"}]}],
            }
        ],
    }
    r = await client.post("/api/pages", json=bad)
    assert r.status_code == 422 and "pages.field_missing" in r.text
    bad["components"][0]["sections"] = [{"fields": [{"key": "od"}, {"key": "od"}]}]
    assert (await client.post("/api/pages", json=bad)).status_code == 422


async def test_form_reference_field_is_searched_in_pages(client, world):
    visit = {
        "name": "Wizyta",
        "fields": [
            {"label": "Temat", "type": "text"},
            {"label": "Klient", "type": "reference", "ref_object": world["client"]},
        ],
    }
    r = await client.post("/api/objects", json=visit)
    assert r.status_code == 201, r.text
    pid = await _form_page(client, {"client": r.json()["id"]})
    url = f"/api/pages/{pid}/components/f/form"
    assert "ref_options" not in (await client.get(url)).json()
    page = (await client.get(f"{url}/refs/klient?limit=1&offset=1")).json()
    assert [x["name"] for x in page["items"]] == ["Beta"] and page["total"] == 3
    found = (await client.get(f"{url}/refs/klient?q=gam")).json()
    assert [x["name"] for x in found["items"]] == ["Gamma"]
    gamma = found["items"][0]["id"]
    by_id = (await client.get(f"{url}/refs/klient?ids={gamma},nie-ma")).json()
    assert [x["name"] for x in by_id["items"]] == ["Gamma"]
    assert (await client.get(f"{url}/refs/temat")).status_code == 404
    narrow = await _form_page(client, {"client": r.json()["id"]}, columns=["temat"])
    hidden = f"/api/pages/{narrow}/components/f/form/refs/klient"
    assert (await client.get(hidden)).status_code == 404


async def test_chat_component_lets_page_viewer_talk_to_private_agent(client, container, world):
    container.runs.runtime = ClaudeCliRuntime([sys.executable, str(FAKE_CLI)])
    agent = (await client.post("/api/agents", json={"name": "Doradca"})).json()["id"]
    spec = {
        "name": "Pomoc",
        "components": [
            {"id": "c", "type": "chat", "agent_id": agent, "greeting": "Dzień dobry", "height": 400}
        ],
    }
    assert (
        await client.post("/api/pages", json={**spec, "components": [{"id": "c", "type": "chat"}]})
    ).status_code == 422
    bad = {**spec, "components": [{**spec["components"][0], "agent_id": "nie-ma"}]}
    r = await client.post("/api/pages", json=bad)
    assert r.status_code == 422 and "pages.agent_missing" in r.text
    pid = (await client.post("/api/pages", json=spec)).json()["id"]
    ola = (await client.post("/api/users", json={"username": "ola", "roles": ["executor"]})).json()
    ewa = (await client.post("/api/users", json={"username": "ewa", "roles": ["executor"]})).json()
    await client.put(f"/api/pages/{pid}/shares", json={"users": [ola["id"]], "roles": []})

    await _act_as(client, container, ola["id"])
    base = f"/api/pages/{pid}/components/c/chat"
    info = (await client.get(base)).json()
    assert info["agent"]["name"] == "Doradca" and info["greeting"] == "Dzień dobry"
    assert info["conversations"] == []
    conv = (await client.post(base)).json()
    sent = await client.post(f"{base}/{conv['id']}/messages", json={"text": "Pomóż mi"})
    assert sent.status_code == 201, sent.text
    await container.runs.wait(sent.json()["id"])
    detail = (await client.get(f"{base}/{conv['id']}")).json()
    assert detail["messages"][0]["status"] == "succeeded"
    assert (await client.get(f"/api/conversations/{conv['id']}")).status_code == 200
    assert [c["id"] for c in (await client.get(base)).json()["conversations"]] == [conv["id"]]
    # poza stroną agent pozostaje niedostępny
    direct = await client.post(
        f"/api/conversations/{conv['id']}/messages", json={"text": "obejście", "attachment_ids": []}
    )
    assert direct.status_code == 404
    assert (await client.post(f"/api/agents/{agent}/conversations", json={})).status_code == 404
    assert (await client.post(f"{base}/{conv['id']}/stop")).status_code == 202

    await _act_as(client, container, ewa["id"])
    assert (await client.get(base)).status_code == 404
    assert (await client.post(base)).status_code == 404
    assert (
        await client.post(f"{base}/{conv['id']}/messages", json={"text": "cudza"})
    ).status_code == 404


async def test_page_list_search_by_name(client):
    for name in ("Śledzenie zamówień", "Magazyn 100%"):
        assert (await client.post("/api/pages", json={"name": name})).status_code == 201

    async def found(q: str) -> list[str]:
        r = await client.get("/api/pages", params={"q": q})
        assert r.status_code == 200, r.text
        return [x["name"] for x in r.json()["items"]]

    assert await found("śledz") == ["Śledzenie zamówień"]
    assert await found("100%") == ["Magazyn 100%"]
    assert await found("nie ma") == []
