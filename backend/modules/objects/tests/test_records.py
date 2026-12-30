# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import json
import os

SPEC = {
    "name": "Klient",
    "fields": [
        {"label": "Nazwa firmy", "type": "text", "required": True, "unique": True},
        {"label": "Obrót", "type": "number", "filterable": True},
        {"label": "Segment", "type": "choice", "options": ["A", "B"]},
        {"label": "Tagi", "type": "multi", "options": ["vip", "nowy"]},
    ],
}


async def _obj(client) -> str:
    r = await client.post("/api/objects", json=SPEC)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _rec(client, oid: str, **data) -> dict:
    r = await client.post(f"/api/objects/{oid}/records", json={"data": data})
    assert r.status_code == 201, r.text
    return r.json()


async def test_create_validates_types_required_and_unknown(client):
    oid = await _obj(client)
    ok = await _rec(client, oid, nazwa_firmy="Acme", obrot="1500,5", segment="A")
    assert ok["data"] == {"nazwa_firmy": "Acme", "obrot": 1500.5, "segment": "A"}
    assert ok["def_version"] == 1
    bad = await client.post(f"/api/objects/{oid}/records", json={"data": {"obrot": "abc"}})
    paths = {i["path"] for i in bad.json()["error"]["issues"]}
    assert bad.status_code == 422 and {"values.nazwa_firmy", "values.obrot"} <= paths
    unknown = await client.post(
        f"/api/objects/{oid}/records", json={"data": {"nazwa_firmy": "X", "cos": 1}}
    )
    assert (
        unknown.status_code == 422
        and unknown.json()["error"]["issues"][0]["code"] == "objects.unknown_field"
    )


async def test_unique_field_blocks_duplicates_case_insensitive(client):
    oid = await _obj(client)
    first = await _rec(client, oid, nazwa_firmy="Acme")
    dup = await client.post(f"/api/objects/{oid}/records", json={"data": {"nazwa_firmy": " acme "}})
    assert (
        dup.status_code == 422 and dup.json()["error"]["issues"][0]["code"] == "objects.duplicate"
    )
    # edycja własnego rekordu z tą samą wartością jest dozwolona
    ok = await client.put(f"/api/objects/{oid}/records/{first['id']}", json={"data": {"obrot": 5}})
    assert ok.status_code == 200 and ok.json()["data"] == {"nazwa_firmy": "Acme", "obrot": 5}


async def test_filters_sort_and_paging(client):
    oid = await _obj(client)
    for name, turnover, seg in (
        ("A1", 10, "A"),
        ("B1", 300, "B"),
        ("C1", 50, "A"),
        ("D1", None, "B"),
    ):
        await _rec(
            client,
            oid,
            nazwa_firmy=name,
            **({"obrot": turnover} if turnover is not None else {}),
            segment=seg,
        )

    def q(filters=None, **kw):
        params = {"filters": json.dumps(filters)} if filters else {}
        return client.get(f"/api/objects/{oid}/records", params={**params, **kw})

    r = (await q([{"field": "segment", "op": "eq", "value": "A"}])).json()
    assert r["total"] == 2
    r = (await q([{"field": "obrot", "op": "gte", "value": 50}], sort="obrot", desc="true")).json()
    assert [x["data"]["nazwa_firmy"] for x in r["items"]] == ["B1", "C1"]
    r = (
        await q(
            [{"field": "nazwa_firmy", "op": "contains", "value": "1"}],
            sort="obrot",
            limit=2,
            offset=1,
        )
    ).json()
    assert r["total"] == 4 and [x["data"]["nazwa_firmy"] for x in r["items"]] == ["C1", "B1"]
    # rekord bez wartości zawsze na końcu
    r = (await q(sort="obrot", desc="true")).json()
    assert r["items"][-1]["data"]["nazwa_firmy"] == "D1"
    bad = await q([{"field": "nie_ma", "op": "eq", "value": 1}])
    assert bad.status_code == 422
    assert (
        await client.get(f"/api/objects/{oid}/records", params={"filters": "{"})
    ).status_code == 422


async def test_soft_delete_hides_record_and_frees_unique_value(client):
    oid = await _obj(client)
    rec = await _rec(client, oid, nazwa_firmy="Acme")
    assert (await client.delete(f"/api/objects/{oid}/records/{rec['id']}")).status_code == 204
    assert (await client.get(f"/api/objects/{oid}/records/{rec['id']}")).status_code == 404
    assert (await client.get(f"/api/objects/{oid}/records")).json()["total"] == 0
    await _rec(client, oid, nazwa_firmy="Acme")
    actions = [e["action"] for e in (await client.get("/api/audit?limit=100")).json()["items"]]
    assert {"object_record.create", "object_record.delete"} <= set(actions)


async def test_removed_field_data_stays_in_record_and_new_version_is_stamped(client):
    oid = await _obj(client)
    rec = await _rec(client, oid, nazwa_firmy="Acme", obrot=7)
    spec = {**SPEC, "fields": [f for f in SPEC["fields"] if f["label"] != "Obrót"]}
    assert (await client.put(f"/api/objects/{oid}", json=spec)).status_code == 200
    after = (
        await client.put(f"/api/objects/{oid}/records/{rec['id']}", json={"data": {"segment": "B"}})
    ).json()
    assert (
        after["data"]["obrot"] == 7
        and after["data"]["segment"] == "B"
        and after["def_version"] == 2
    )
    rejected = await client.post(
        f"/api/objects/{oid}/records", json={"data": {"nazwa_firmy": "Z", "obrot": 1}}
    )
    assert rejected.status_code == 422


async def test_csv_export_escapes_formulas(client):
    oid = await _obj(client)
    await _rec(client, oid, nazwa_firmy="=SUM(A1)", obrot=3, tagi=["vip", "nowy"])
    r = await client.get(f"/api/objects/{oid}/records.csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    lines = r.text.lstrip("﻿").splitlines()
    assert lines[0] == "Nazwa firmy;Obrót;Segment;Tagi"
    assert lines[1] == "'=SUM(A1);3;;vip, nowy"


async def test_filtering_and_sorting_stay_fast_on_thousands_of_records(client, container):
    import time

    from modules import objects
    from modules.objects import ObjectRecord, indexing

    oid = await _obj(client)
    async with container.db.sessionmaker() as s:
        s.add_all(
            ObjectRecord(
                object_id=oid,
                def_version=1,
                data={
                    "nazwa_firmy": f"Firma {i}",
                    "obrot": i % 500,
                    "segment": "A" if i % 2 else "B",
                },
                created_by="user:test",
            )
            for i in range(5000)
        )
        await s.commit()
        obj = await s.get(objects.ObjectDef, oid)
        assert obj is not None
        assert await indexing.reindex_object(s, obj) == 5000
        await s.commit()
    started = time.perf_counter()
    r = await client.get(
        f"/api/objects/{oid}/records",
        params={
            "filters": json.dumps(
                [
                    {"field": "obrot", "op": "gte", "value": 400},
                    {"field": "segment", "op": "eq", "value": "A"},
                ]
            ),
            "sort": "obrot",
            "desc": "true",
            "limit": 20,
        },
    )
    took = time.perf_counter() - started
    body = r.json()
    assert r.status_code == 200 and body["total"] == 500 and len(body["items"]) == 20
    assert body["items"][0]["data"]["obrot"] == 499
    assert took < 5, f"zapytanie trwało {took:.1f} s"


async def test_hundred_thousand_records_page_and_sort_in_sql(client, container):
    import time
    import uuid

    from sqlalchemy import insert

    from modules import objects
    from modules.objects import ObjectRecord, indexing

    oid = await _obj(client)
    async with container.db.sessionmaker() as s:
        for start in range(0, 100_000, 10_000):
            await s.execute(
                insert(ObjectRecord),
                [
                    {
                        "id": str(uuid.uuid4()),
                        "object_id": oid,
                        "def_version": 1,
                        "data": {"nazwa_firmy": f"Firma {i}", "obrot": i % 1000},
                        "created_by": "user:test",
                    }
                    for i in range(start, start + 10_000)
                ],
            )
        await s.commit()
        obj = await s.get(objects.ObjectDef, oid)
        assert obj is not None
        assert await indexing.reindex_object(s, obj) == 100_000
        await s.commit()
    started = time.perf_counter()
    r = await client.get(
        f"/api/objects/{oid}/records",
        params={
            "filters": json.dumps([{"field": "obrot", "op": "gte", "value": 990}]),
            "sort": "obrot",
            "desc": "true",
            "limit": 25,
            "offset": 150,
        },
    )
    took = time.perf_counter() - started
    body = r.json()
    assert r.status_code == 200 and body["total"] == 1000 and len(body["items"]) == 25
    assert body["items"][0]["data"]["obrot"] == 998
    # przy testach równoległych procesor dzielą inne procesy
    limit = 15 if os.environ.get("PYTEST_XDIST_WORKER") else 5
    assert took < limit, f"zapytanie trwało {took:.1f} s"
    plain = await client.get(f"/api/objects/{oid}/records", params={"limit": 10, "sort": "obrot"})
    assert plain.json()["total"] == 100_000 and plain.json()["items"][0]["data"]["obrot"] == 0


async def test_fields_can_be_grouped_in_sections_and_records_still_validate(client):
    spec = {
        "name": "Kontakt",
        "fields": [
            {"label": "Imię", "required": True, "section": "Dane podstawowe"},
            {"label": "Telefon", "section": "Kontakt"},
            {"label": "Nazwisko", "section": "Dane podstawowe"},
            {"label": "Uwagi"},
        ],
    }
    r = await client.post("/api/objects", json=spec)
    assert r.status_code == 201, r.text
    obj = r.json()
    assert [f["section"] for f in obj["fields"]] == [
        "Dane podstawowe",
        "Kontakt",
        "Dane podstawowe",
        "",
    ]
    ok = await client.post(
        f"/api/objects/{obj['id']}/records",
        json={"data": {"imie": "Ala", "telefon": "123", "uwagi": "x"}},
    )
    assert ok.status_code == 201, ok.text
    bad = await client.post(f"/api/objects/{obj['id']}/records", json={"data": {"telefon": "1"}})
    assert bad.status_code == 422
    moved = [dict(f, section="Kontakt") if f["key"] == "uwagi" else f for f in obj["fields"]]
    upd = await client.put(f"/api/objects/{obj['id']}", json={**spec, "fields": moved})
    assert upd.status_code == 200 and upd.json()["version"] == 1


async def test_indexed_filters_give_same_results_as_python_and_follow_changes(client):
    spec = {
        "name": "Indeks",
        "fields": [
            {"label": "Nazwa", "unique": True},
            {"label": "Kwota", "type": "number", "filterable": True},
            {"label": "Miasto", "filterable": True},
            {"label": "Tagi", "type": "multi", "options": ["a", "b"], "filterable": True},
            {"label": "Notatka"},
        ],
    }
    oid = (await client.post("/api/objects", json=spec)).json()["id"]
    rows = [
        ("Anna", 10, "Łódź", ["a"], "x"),
        ("Bob", 55.5, "Gdańsk", ["a", "b"], "y"),
        ("Cezary", 100, "łódź", [], "z"),
        ("Dan", None, None, None, "x"),
    ]
    for n, k, m, tg, nt in rows:
        data = {
            "nazwa": n,
            "notatka": nt,
            **({"kwota": k} if k is not None else {}),
            **({"miasto": m} if m else {}),
            **({"tagi": tg} if tg else {}),
        }
        await _rec(client, oid, **data)

    async def names(*flt):
        r = await client.get(
            f"/api/objects/{oid}/records",
            params={"filters": json.dumps(list(flt)), "sort": "nazwa"},
        )
        assert r.status_code == 200, r.text
        return [x["data"]["nazwa"] for x in r.json()["items"]]

    assert await names({"field": "kwota", "op": "gte", "value": 55}) == ["Bob", "Cezary"]
    assert await names({"field": "kwota", "op": "lt", "value": "50,5"}) == ["Anna"]
    assert await names({"field": "kwota", "op": "eq", "value": 10}) == ["Anna"]
    assert await names({"field": "miasto", "op": "eq", "value": "ŁÓDŹ"}) == ["Anna", "Cezary"]
    assert await names({"field": "miasto", "op": "contains", "value": "dź"}) == ["Anna", "Cezary"]
    assert await names({"field": "miasto", "op": "ne", "value": "Łódź"}) == ["Bob", "Dan"]
    assert await names({"field": "tagi", "op": "eq", "value": "b"}) == ["Bob"]
    assert await names({"field": "notatka", "op": "eq", "value": "x"}) == [
        "Anna",
        "Dan",
    ]  # pole bez indeksu: Python
    assert await names(
        {"field": "kwota", "op": "gt", "value": 5}, {"field": "notatka", "op": "eq", "value": "x"}
    ) == ["Anna"]
    # unikalność przez indeks, także po zmianie rekordu
    dup = await client.post(f"/api/objects/{oid}/records", json={"data": {"nazwa": "ANNA"}})
    assert (
        dup.status_code == 422 and dup.json()["error"]["issues"][0]["code"] == "objects.duplicate"
    )
    anna = (await client.get(f"/api/objects/{oid}/records", params={"sort": "nazwa"})).json()[
        "items"
    ][0]
    await client.put(
        f"/api/objects/{oid}/records/{anna['id']}", json={"data": {"nazwa": "Ania", "kwota": 999}}
    )
    assert await names({"field": "kwota", "op": "gte", "value": 900}) == ["Ania"]
    assert (
        await client.post(f"/api/objects/{oid}/records", json={"data": {"nazwa": "Anna"}})
    ).status_code == 201
    await client.delete(f"/api/objects/{oid}/records/{anna['id']}")
    assert await names({"field": "kwota", "op": "gte", "value": 900}) == []
    # pole staje się filtrowalne po fakcie: indeks jest przebudowywany dla istniejących rekordów
    obj = (await client.get(f"/api/objects/{oid}")).json()
    fields = [dict(f, filterable=True) if f["key"] == "notatka" else f for f in obj["fields"]]
    assert (
        await client.put(f"/api/objects/{oid}", json={**spec, "fields": fields})
    ).status_code == 200
    assert await names({"field": "notatka", "op": "eq", "value": "x"}) == ["Dan"]


async def test_reference_field_points_at_existing_record_and_returns_labels(client):
    firms = await _obj(client)
    acme = await _rec(client, firms, nazwa_firmy="Acme")
    spec = {
        "name": "Kontakt",
        "fields": [
            {"label": "Imię", "type": "text"},
            {"label": "Firma", "type": "reference", "ref_object": firms},
        ],
    }
    created = await client.post("/api/objects", json=spec)
    assert created.status_code == 201, created.text
    contacts = created.json()["id"]

    ok = await _rec(client, contacts, imie="Ola", firma=acme["id"])
    assert ok["data"]["firma"] == acme["id"]
    listed = await client.get(f"/api/objects/{contacts}/records")
    assert listed.json()["refs"] == {"firma": {acme["id"]: "Acme"}}

    bad = await client.post(
        f"/api/objects/{contacts}/records", json={"data": {"imie": "Jan", "firma": "nie-ma"}}
    )
    assert bad.status_code == 422
    assert bad.json()["error"]["issues"][0]["code"] == "objects.bad_reference"


async def test_reference_field_needs_existing_target_object(client):
    spec = {
        "name": "Sierota",
        "fields": [{"label": "Ktoś", "type": "reference", "ref_object": "x"}],
    }
    r = await client.post("/api/objects", json=spec)
    assert r.status_code == 422
    assert r.json()["error"]["issues"][0]["code"] == "objects.bad_ref_object"
    no_target = await client.post(
        "/api/objects",
        json={"name": "Bez celu", "fields": [{"label": "Ktoś", "type": "reference"}]},
    )
    assert no_target.status_code == 422


async def test_or_groups_combine_with_and(client):
    """(A LUB B) I C: ta sama grupa > 0 to LUB, grupa 0 to osobny warunek (I); także dla pól bez indeksu."""
    oid = await _obj(client)
    for name, turnover, seg in (
        ("A1", 10, "A"),
        ("B1", 300, "B"),
        ("C1", 50, "A"),
        ("D1", 500, "B"),
    ):
        await _rec(client, oid, nazwa_firmy=name, obrot=turnover, segment=seg)

    async def names(*flt):
        r = await client.get(
            f"/api/objects/{oid}/records",
            params={"filters": json.dumps(list(flt)), "sort": "nazwa_firmy"},
        )
        assert r.status_code == 200, r.text
        return [x["data"]["nazwa_firmy"] for x in r.json()["items"]]

    or_ab = [
        {"field": "nazwa_firmy", "op": "eq", "value": "A1", "group": 1},
        {"field": "nazwa_firmy", "op": "eq", "value": "B1", "group": 1},
    ]
    assert await names(*or_ab) == ["A1", "B1"]
    assert await names(*or_ab, {"field": "obrot", "op": "gt", "value": 100}) == ["B1"]
    both = [
        {"field": "segment", "op": "eq", "value": "A", "group": 2},
        {"field": "obrot", "op": "gte", "value": 300, "group": 2},
    ]
    assert await names(*both) == ["A1", "B1", "C1", "D1"]


async def test_filter_tree_with_nested_or_and_brackets(client):
    oid = await _obj(client)
    rows = [
        ("R1", 10, "A", ["vip"]),
        ("R2", 2000, "B", []),
        ("R3", 2000, "A", ["nowy"]),
        ("R4", 50, "B", ["vip"]),
        ("R5", 5000, "B", ["vip"]),
    ]
    for name, turnover, seg, tags in rows:
        await _rec(client, oid, nazwa_firmy=name, obrot=turnover, segment=seg, tagi=tags)

    async def names(tree) -> list[str]:
        r = await client.get(
            f"/api/objects/{oid}/records",
            params={"filters": json.dumps(tree), "sort": "nazwa_firmy"},
        )
        assert r.status_code == 200, r.text
        return [x["data"]["nazwa_firmy"] for x in r.json()["items"]]

    # (Segment = A LUB Obrót > 1000) I (Tagi zawiera vip LUB (Segment = B I Obrót < 3000))
    tree = {
        "op": "and",
        "items": [
            {
                "op": "or",
                "items": [
                    {"field": "segment", "op": "eq", "value": "A"},
                    {"field": "obrot", "op": "gt", "value": 1000},
                ],
            },
            {
                "op": "or",
                "items": [
                    {"field": "tagi", "op": "contains", "value": "vip"},
                    {
                        "op": "and",
                        "items": [
                            {"field": "segment", "op": "eq", "value": "B"},
                            {"field": "obrot", "op": "lt", "value": 3000},
                        ],
                    },
                ],
            },
        ],
    }
    assert await names(tree) == ["R1", "R2", "R5"]
    # cała grupa LUB na samym szczycie
    assert await names(
        {
            "op": "or",
            "items": [
                {"field": "nazwa_firmy", "op": "eq", "value": "R4"},
                {"field": "obrot", "op": "gte", "value": 5000},
            ],
        }
    ) == ["R4", "R5"]
    # dawny format: lista z group (ta sama liczba = LUB)
    legacy = [
        {"field": "segment", "op": "eq", "value": "B", "group": 0},
        {"field": "obrot", "op": "lt", "value": 100, "group": 1},
        {"field": "obrot", "op": "gt", "value": 4000, "group": 1},
    ]
    assert await names(legacy) == ["R4", "R5"]


async def test_filter_tree_limits(client):
    oid = await _obj(client)
    deep: dict = {"field": "segment", "op": "eq", "value": "A"}
    for _ in range(5):
        deep = {"op": "and", "items": [deep]}
    r = await client.get(f"/api/objects/{oid}/records", params={"filters": json.dumps(deep)})
    assert r.status_code == 422 and r.json()["error"]["issues"][0]["code"] == "objects.bad_filter"
    many = {"op": "or", "items": [{"field": "segment", "op": "eq", "value": "A"}] * 51}
    r = await client.get(f"/api/objects/{oid}/records", params={"filters": json.dumps(many)})
    assert r.status_code == 422
