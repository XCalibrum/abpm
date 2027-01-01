# SPDX-License-Identifier: LicenseRef-ABPM
"""Obiekty zewnętrzne: rekordy z systemu usługi z łącznikiem w liście, zapisie, odwołaniach, stronach i procesie."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest
from sqlalchemy import select

from app.core import filter_expr
from app.core.errors import Conflict, DomainError
from modules import objects, pages, services
from modules.audit import AuditLog
from modules.identity import User
from modules.objects import external
from modules.pages import data as page_data
from modules.services import connectors
from modules.services.tests.sample_connector import SqliteConnector


@pytest.fixture
async def shop(client, container, monkeypatch):
    found = SqliteConnector()
    found.db.executescript(
        "CREATE TABLE customers (code TEXT PRIMARY KEY, name TEXT);"
        "INSERT INTO customers VALUES ('k1', 'Anna Próbna'), ('k2', 'Jan Testowy');"
        "ALTER TABLE orders ADD COLUMN customer TEXT;"
        "ALTER TABLE orders ADD COLUMN placed TEXT;"
        "UPDATE orders SET customer = 'k1', placed = '2026-03-0' || id || ' 10:30:00';"
    )

    class Source:
        def connectors(self) -> dict[str, Any]:
            return {"demo.sample": found}

    async def describe(conn, name):
        info = found.db.execute(f'PRAGMA table_info("{name}")').fetchall()
        kinds = {"INTEGER": "integer", "REAL": "number", "TEXT": "text"}
        return {
            "columns": [
                {"name": r[1], "type": "datetime" if r[1] == "placed" else kinds[r[2]]}
                for r in info
            ],
            "key": [r[1] for r in info if r[5]],
        }

    monkeypatch.setattr(found, "describe", describe)
    monkeypatch.setattr(connectors, "PROVIDERS", [Source()])
    http = container.services.http
    http.policy = replace(http.policy, allow_hosts=("db.example.com",))
    r = await client.post(
        "/api/services",
        json={
            "name": "Sklep",
            "connector": {"id": "demo.sample", "options": {"host": "db.example.com"}},
        },
    )
    assert r.status_code == 201, r.text
    found.service_id = r.json()["id"]
    return found


async def _object(client, shop, resource: str, name: str, fields=None, **extra) -> dict[str, Any]:
    source = {"service_id": shop.service_id, "resource": resource}
    seen = await client.post("/api/objects/external/preview", json={"external": source})
    assert seen.status_code == 200, seen.text
    found = seen.json()
    body = {
        "name": name,
        "fields": fields(found["fields"]) if fields else found["fields"],
        "external": {**source, "key": found["key"], **extra},
    }
    r = await client.post("/api/objects", json=body)
    assert r.status_code == 201, r.text
    # klient testowy publikuje obiekt od razu po utworzeniu
    return (await client.get(f"/api/objects/{r.json()['id']}")).json()


async def _orders(client, shop, **extra) -> tuple[dict[str, Any], dict[str, Any]]:
    customers = await _object(client, shop, "customers", "Klienci")

    def fields(found):
        for f in found:
            if f["key"] == "customer":
                f.update(type="reference", ref_object=customers["id"])
        return found

    return customers, await _object(client, shop, "orders", "Zamówienia", fields, **extra)


async def test_records_are_read_live_with_filters_sort_and_reference_names(client, shop):
    _customers, orders = await _orders(client, shop)
    assert [(f["key"], f["type"]) for f in orders["fields"]] == [
        ("id", "number"),
        ("city", "text"),
        ("total", "number"),
        ("customer", "reference"),
        ("placed", "date"),
    ]
    url = f"/api/objects/{orders['id']}/records"
    body = (await client.get(url)).json()
    assert [r["data"]["id"] for r in body["items"]] == [3, 2, 1] and body["total"] == 3
    first = body["items"][-1]
    assert first["data"]["placed"] == "2026-03-01T10:30"
    assert body["refs"]["customer"][first["data"]["customer"]] == "Anna Próbna"
    shop.db.execute("UPDATE orders SET city = 'Sopot' WHERE id = 1")
    assert (await client.get(f"{url}/{first['id']}")).json()["data"]["city"] == "Sopot"

    def where(*items):
        tree = filter_expr.FilterGroup(
            items=[filter_expr.Condition(field=f, op=o, value=v) for f, o, v in items]
        )
        return {"filters": tree.model_dump_json(), "sort": "total"}

    got = (await client.get(url, params=where(("total", "gte", "10")))).json()
    assert [r["data"]["id"] for r in got["items"]] == [1, 2]
    got = (
        await client.get(url, params=where(("customer", "eq", first["data"]["customer"])))
    ).json()
    assert got["total"] == 3
    got = (await client.get(url, params=where(("total", "eq", "abc")))).json()
    assert got["total"] == 0
    assert (await client.get(f"{url}/ext_{orders['id'][:8]}_zly")).status_code == 404


async def test_writing_needs_its_own_switch_and_is_audited(client, container, shop):
    _customers, orders = await _orders(client, shop)
    url = f"/api/objects/{orders['id']}"
    r = await client.post(f"{url}/records", json={"data": {"city": "Gdańsk"}})
    assert r.status_code == 403 and r.json()["error"]["code"] == "objects.external_readonly"
    r = await client.put(
        f"{url}/external", json={**orders["external"], "allow_create": True, "allow_update": True}
    )
    assert r.status_code == 200, r.text
    r = await client.post(
        f"{url}/records", json={"data": {"city": "Gdańsk", "placed": "2026-04-01T08:00"}}
    )
    assert r.status_code == 201, r.text
    made = r.json()
    assert made["data"]["id"] == 4
    r = await client.put(f"{url}/records/{made['id']}", json={"data": {"total": 12.5}})
    assert r.json()["data"] == {**made["data"], "total": 12.5}
    assert shop.db.execute("SELECT city, total FROM orders WHERE id = 4").fetchone() == (
        "Gdańsk",
        12.5,
    )
    assert (await client.delete(f"{url}/records/{made['id']}")).status_code == 403
    r = await client.put(f"{url}/records/{made['id']}", json={"data": {"customer": "ext_zly"}})
    assert r.status_code == 422
    async with container.db.sessionmaker() as s:
        seen = [a.action for a in await s.scalars(select(AuditLog))]
    assert "object_record.create" in seen and "object_record.update" in seen


async def test_definition_is_checked_against_the_source(client, shop):
    source = {"service_id": shop.service_id, "resource": "orders", "key": ["id"]}
    bad = {"name": "Zły", "external": source, "fields": [{"label": "X", "key": "x"}]}
    r = await client.post("/api/objects", json=bad)
    assert r.status_code == 422 and "brak kolumny" in r.text
    bad["fields"] = [{"label": "Plik", "key": "city", "type": "file"}]
    assert (await client.post("/api/objects", json=bad)).status_code == 422
    query = {"service_id": shop.service_id, "source": "query", "key": ["city"]}
    r = await client.post(
        "/api/objects/external/preview", json={"external": {**query, "query": "DELETE FROM orders"}}
    )
    assert r.status_code == 422 and "czyta" in r.text
    query["query"] = "SELECT city, count(*) AS n FROM orders GROUP BY city"
    seen = (await client.post("/api/objects/external/preview", json={"external": query})).json()
    assert [(f["key"], f["type"]) for f in seen["fields"]] == [("city", "text"), ("n", "number")]
    body = {"name": "Miasta", "external": {**query, "allow_update": True}, "fields": seen["fields"]}
    assert (await client.post("/api/objects", json=body)).status_code == 422
    native = (await client.post("/api/objects", json={"name": "Zwykły"})).json()
    r = await client.put(f"/api/objects/{native['id']}/external", json=source)
    assert r.status_code == 409


async def test_owner_without_the_service_loses_the_data(client, container, shop):
    _customers, orders = await _orders(client, shop)
    async with container.db.sessionmaker() as s:
        other = User(
            username="inna", email="inna@example.com", display_name="Inna", password_hash="x"
        )
        s.add(other)
        await s.flush()
        (await s.get(objects.ObjectDef, orders["id"])).owner_id = other.id
        await s.commit()
        obj = await objects.get_live(s, orders["id"])
        with pytest.raises(DomainError, match="nie ma już prawa"):
            await objects.records.query_records(s, obj)


async def test_pages_count_in_the_source_without_pulling_rows(client, container, shop):
    _customers, orders = await _orders(client, shop)
    shop.db.execute("INSERT INTO orders VALUES (9, NULL, NULL, NULL, '2026-05-02 09:00:00')")

    def component(**kw):
        return pages.Component.model_validate({"id": "c1", "object_id": orders["id"], **kw})

    async with container.db.sessionmaker() as s:
        shop.selects = 0
        kpi = await page_data._kpi(s, component(type="kpi", metric="avg", field="total"), {})
        assert kpi == {"value": 12.5, "metric": "avg", "count": 4}
        chart = await page_data._chart(
            s,
            component(type="chart", chart="bar", group_by="city", metric="sum", field="total"),
            {},
        )
        assert [(p["label"], p["value"]) for p in chart["points"]][:2] == [
            ("Gdynia", 20),
            ("Kraków", 17.5),
        ]
        months = await page_data._chart(
            s,
            component(
                type="chart", chart="line", group_by="placed", metric="count", date_unit="month"
            ),
            {},
        )
        assert [(p["label"], p["value"]) for p in months["points"]] == [
            ("2026-03", 3),
            ("2026-05", 1),
        ]
        assert shop.selects == 0
        picked = await page_data.filter_options(
            s, component(type="filter", field="city", param="miasto")
        )
        assert picked["options"] == ["Gdynia", "Kraków"]


async def test_upsert_search_and_split_scope(client, container, shop):
    _customers, orders = await _orders(client, shop, allow_create=True, allow_update=True)
    async with container.db.sessionmaker() as s:
        obj = await objects.get_live(s, orders["id"])
        rec, new = await objects.records.upsert_by_keys(
            s, obj, ["city"], {"city": "Gdynia", "total": 99}, created_by="run:x"
        )
        assert not new and rec.data["total"] == 99
        with pytest.raises(Conflict):
            await objects.records.upsert_by_keys(
                s, obj, ["city"], {"city": "Kraków"}, created_by="run:x"
            )
        assert (await objects.records.find(s, rec.id)).data["city"] == "Gdynia"
        found = await external.search_text(s, obj, "gdy", 5)
        assert [r.data["id"] for r in found] == [2]
        writer = objects.locks.Writer(run_id="r", label="", scope="s")
        with objects.locks.writing(writer), pytest.raises(Conflict, match="Rozdziel"):
            await objects.records.update_record(s, obj, rec.id, {"total": 1}, actor_id="run:r")
        origin = await objects.records.origin(s, [rec.id])
        assert origin.label != "foreign"
        svc = await services.get(s, shop.service_id)
        svc.settings = {**svc.settings, "external_data": True}
        await s.flush()
        assert (await objects.records.origin(s, [rec.id])).label == "foreign"


async def test_export_of_external_object_is_refused(client, shop):
    _customers, orders = await _orders(client, shop)
    r = await client.get(f"/api/objects/{orders['id']}/export")
    assert r.status_code == 409 and "zewnętrzny" in r.text
