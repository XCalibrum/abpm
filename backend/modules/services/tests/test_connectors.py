# SPDX-License-Identifier: LicenseRef-ABPM
"""Port łączników: usługa systemu z dodatku, zapytania jako operacje, wiązane parametry i odczyt ustalany z treści."""

from __future__ import annotations

import re
import sqlite3
from dataclasses import replace
from decimal import Decimal
from typing import Any, ClassVar

import pytest

from modules.services import connectors
from modules.services.spec import OperationDef

WRITES = ("insert", "update", "delete")


class SqliteConnector:
    """Łącznik próbny na prawdziwej bazie SQLite w pamięci."""

    label: ClassVar = {"pl": "Próbna baza", "en": "Sample database"}
    language = "sql"
    example = "SELECT 1"
    fields: ClassVar = [
        {"key": "host", "label": {"pl": "Serwer", "en": "Host"}, "type": "text", "required": True},
        {"key": "port", "label": {"pl": "Port", "en": "Port"}, "type": "number", "default": 5432},
        {"key": "tls", "label": {"pl": "TLS", "en": "TLS"}, "type": "boolean", "default": True},
    ]
    credentials: ClassVar = ["basic"]

    def __init__(self) -> None:
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.db.executescript(
            "CREATE TABLE orders (id INTEGER PRIMARY KEY, city TEXT, total REAL);"
            "INSERT INTO orders VALUES (1, 'Kraków', 10.5), (2, 'Gdynia', 20), (3, 'Kraków', 7);"
        )
        self.seen: list[connectors.Connection] = []
        self.fail: Exception | None = None

    def clean(self, options: dict[str, Any]) -> tuple[dict[str, Any], str]:
        if " " in options["host"]:
            raise ValueError("Adres serwera nie ma spacji.")
        return options, f"sample://{options['host']}:{options['port']}"

    def targets(self, options: dict[str, Any]) -> list[tuple[str, int]]:
        return [(options["host"], options["port"])]

    def check(self, text: str) -> dict[str, Any]:
        word = text.split()[0].lower()
        if word not in ("select", *WRITES):
            return {"problems": [{"message": "Nieznane polecenie.", "line": 1, "column": 1}]}
        return {
            "read_only": word == "select",
            "params": re.findall(r":([a-z_]+)", text),
            "formatted": text.strip(),
        }

    async def test(self, conn: connectors.Connection) -> str:
        self.seen.append(conn)
        return "Próbna 1.0"

    async def run(self, conn, text, values, *, max_rows, read_only):
        self.seen.append(conn)
        if self.fail:
            raise self.fail
        cur = self.db.execute(text, values)
        if cur.description is None:
            return {"rows": [], "affected": cur.rowcount}
        names = [d[0] for d in cur.description]
        rows = [dict(zip(names, r, strict=True)) for r in cur.fetchmany(max_rows + 1)]
        return {"columns": [{"name": n, "type": "text"} for n in names], "rows": rows}

    async def resources(self, conn, q, limit, offset):
        return {"items": [{"name": "orders", "kind": "table", "description": ""}], "total": 1}

    async def describe(self, conn, name):
        return {
            "columns": [{"name": "id", "type": "integer"}, {"name": "x", "type": "blob"}],
            "key": ["id"],
        }


def _allow(container, *hosts: str) -> None:
    http = container.services.http
    http.policy = replace(http.policy, allow_hosts=hosts)


@pytest.fixture
def sample(container, monkeypatch):
    found = SqliteConnector()

    class Source:
        def connectors(self) -> dict[str, Any]:
            return {"demo.sample": found}

    monkeypatch.setattr(connectors, "PROVIDERS", [Source()])
    _allow(container, "db.example.com")
    return found


async def _credential(client) -> str:
    r = await client.post(
        "/api/credentials",
        json={
            "name": "Baza",
            "kind": "basic",
            "secret": {"username": "reader", "password": "tajne-haslo"},
        },
    )
    return r.json()["id"]


async def _service(client, **options) -> dict[str, Any]:
    r = await client.post(
        "/api/services",
        json={
            "name": "Hurtownia",
            "credential_id": await _credential(client),
            "connector": {"id": "demo.sample", "options": {"host": "db.example.com", **options}},
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _call(client, svc, op, args):
    return await client.post(f"/api/services/{svc['id']}/operations/{op}/call", json={"args": args})


async def _add(client, svc, name, text, **extra):
    return await client.post(
        f"/api/services/{svc['id']}/operations",
        json={"name": name, "operation": {"protocol": "query", "query": {"text": text}, **extra}},
    )


async def test_service_starts_with_ready_operations_and_no_secret_in_address(client, sample):
    listed = (await client.get("/api/services/connectors")).json()["items"]
    assert [(c["id"], c["language"]) for c in listed] == [("demo.sample", "sql")]
    svc = await _service(client)
    assert svc["format"] == "connector" and svc["base_url"] == "sample://db.example.com:5432"
    assert svc["settings"]["environments"]["test"]["options"] == {
        "host": "db.example.com",
        "port": 5432,
        "tls": True,
    }
    assert [(o["name"], o["read_only"], o["enabled"]) for o in svc["operations"]] == [
        ("zasoby", True, True),
        ("zapytanie", True, True),
        ("zmiana", False, False),
    ]
    tested = (await client.post(f"/api/services/{svc['id']}/test")).json()
    assert tested["ok"] and "Próbna 1.0" in tested["message"]
    assert sample.seen[0].credential.secret["username"] == "reader"


async def test_bad_connection_fields_point_at_the_field(client, sample):
    r = await client.post(
        "/api/services",
        json={
            "name": "Zła",
            "connector": {"id": "demo.sample", "options": {"port": "abc", "x": 1}},
        },
    )
    assert r.status_code == 422
    text = r.text
    assert "Serwer" in text and "options.port" in text and "Nieznane pole" in text
    r = await client.post("/api/services", json={"name": "Brak", "connector": {"id": "demo.none"}})
    assert r.status_code == 409 and r.json()["error"]["code"] == "services.connector_missing"


async def test_free_query_only_reads_and_binds_values(client, sample):
    svc = await _service(client)
    args = {"query": "SELECT id FROM orders WHERE city = :city", "params": {"city": "Kraków"}}
    body = (await _call(client, svc, "zapytanie", args)).json()["body"]
    assert body["rows"] == [{"id": 1}, {"id": 3}] and body["truncated"] is False
    evil = {**args, "params": {"city": "x' OR '1'='1"}}
    assert (await _call(client, svc, "zapytanie", evil)).json()["body"]["rows"] == []
    r = await _call(client, svc, "zapytanie", {"query": "DELETE FROM orders"})
    assert r.status_code == 422 and "tylko czyta" in r.text
    r = await _call(client, svc, "zapytanie", {"query": args["query"]})
    assert r.status_code == 422 and "city" in r.text
    assert (await _call(client, svc, "zmiana", {"query": "DELETE FROM orders"})).status_code == 409


async def test_saved_query_takes_params_and_mode_from_its_text(client, sample):
    svc = await _service(client)
    r = await _add(
        client,
        svc,
        "zamowienia",
        "SELECT id FROM orders WHERE city = :city AND total > :low",
        params=[
            {"name": "low", "location": "bind", "schema": {"type": "number"}},
            {"name": "stary", "location": "bind"},
        ],
    )
    assert r.status_code == 201, r.text
    op = next(o for o in r.json()["operations"] if o["name"] == "zamowienia")
    assert op["read_only"] is True and [p["name"] for p in op["params"]] == ["city", "low"]
    done = await _call(client, svc, "zamowienia", {"city": "Kraków", "low": "8"})
    assert done.json()["body"]["rows"] == [{"id": 1}]
    # zapis udający odczyt zostaje zapisem, a przełącznik tego nie zmieni
    r = await _add(client, svc, "kasuj", "DELETE FROM orders WHERE id = :id", read_only=True)
    assert next(o for o in r.json()["operations"] if o["name"] == "kasuj")["read_only"] is False
    r = await client.patch(
        f"/api/services/{svc['id']}", json={"operations": {"kasuj": {"read_only": True}}}
    )
    assert next(o for o in r.json()["operations"] if o["name"] == "kasuj")["read_only"] is False
    r = await _add(client, svc, "zle", "DROP TABLE orders")
    assert r.status_code == 422 and "Nieznane polecenie" in r.text


async def test_catalog_describe_and_trial(client, sample):
    svc = await _service(client)
    url = f"/api/services/{svc['id']}"
    assert (await client.get(f"{url}/resources")).json()["items"][0]["name"] == "orders"
    described = (await client.get(f"{url}/resources/describe", params={"name": "orders"})).json()
    assert [c["type"] for c in described["columns"]] == ["integer", "text"]
    assert described["key"] == ["id"]
    assert (await _call(client, svc, "zasoby", {"resource": "orders"})).json()["body"]["key"] == [
        "id"
    ]
    tried = await client.post(f"{url}/query", json={"text": "SELECT id FROM orders", "max_rows": 2})
    assert len(tried.json()["rows"]) == 2 and tried.json()["truncated"] is True
    r = await client.post(f"{url}/query", json={"text": "DELETE FROM orders"})
    assert r.status_code == 422


async def test_private_address_and_driver_errors_are_human_and_without_secrets(
    client, container, sample
):
    svc = await _service(client)
    sample.fail = RuntimeError("login failed for reader using tajne-haslo")
    r = await _call(client, svc, "zapytanie", {"query": "SELECT 1"})
    assert r.status_code == 502 and "odrzucił" in r.text and "tajne-haslo" not in r.text
    sample.fail = ConnectionResetError("closed")
    r = await _call(client, svc, "zapytanie", {"query": "SELECT 1"})
    assert r.json()["error"]["code"] == "service.unreachable"
    sample.fail = None
    _allow(container)
    moved = {**svc["settings"]}
    moved["environments"]["test"]["options"]["host"] = "127.0.0.1"
    del moved["broker" if "broker" in moved else "connector"]
    r = await client.patch(f"/api/services/{svc['id']}", json={"settings": moved})
    assert r.status_code == 200 and r.json()["base_url"] == "sample://127.0.0.1:5432"
    before = len(sample.seen)
    r = await _call(client, svc, "zapytanie", {"query": "SELECT 1"})
    assert r.json()["error"]["code"] == "service.denied" and len(sample.seen) == before


async def test_saving_environments_without_options_keeps_the_connection(client, sample):
    svc = await _service(client)
    settings = {
        "active_environment": "test",
        "environments": {"test": {"credential_id": svc["credential_id"]}},
    }
    r = await client.patch(f"/api/services/{svc['id']}", json={"settings": settings})
    assert r.status_code == 200, r.text
    assert r.json()["settings"]["environments"]["test"]["options"]["host"] == "db.example.com"
    assert r.json()["settings"]["connector"] == "demo.sample"
    r = await client.patch(f"/api/services/{svc['id']}", json={"base_url": "https://a.example.com"})
    assert r.status_code == 422


def test_values_become_json_without_losing_digits():
    assert connectors.plain(Decimal("10.50")) == 10.5
    assert connectors.plain(Decimal("0.12345678901234567890")) == "0.12345678901234567890"
    assert connectors.plain(float("nan")) is None
    assert connectors.plain({"a": (b"\x00", Decimal("3"))}) == {"a": ["AA==", 3]}


def test_query_belongs_only_to_query_protocol():
    with pytest.raises(ValueError):
        OperationDef.model_validate({"protocol": "query"})
    with pytest.raises(ValueError):
        OperationDef.model_validate({"query": {"text": "SELECT 1"}})
    with pytest.raises(ValueError):
        OperationDef.model_validate({"params": [{"name": "a", "location": "bind"}]})
