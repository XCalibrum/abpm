# SPDX-License-Identifier: LicenseRef-ABPM
"""Port łączników: usługa systemu z dodatku, zapytania jako operacje, wiązane parametry i odczyt ustalany z treści."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest

from modules.services import connectors
from modules.services.spec import OperationDef
from modules.services.tests.sample_connector import SqliteConnector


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


async def test_list_by_format(client, sample):
    svc = await _service(client)
    assert (await client.get("/api/services/connectors")).json()["items"][0]["keywords"] == []
    found = (await client.get("/api/services?format=connector")).json()
    assert [s["id"] for s in found["items"]] == [svc["id"]]
    assert (await client.get("/api/services?format=manual")).json()["total"] == 0


# ---------------------------------------------------------------- pomoc AI przy zapytaniu


async def test_ai_writes_a_query_from_table_names_and_the_answer_is_checked(
    client, sample, agent_reply
):
    svc = await _service(client)
    answers = iter(["```sql\nBREDZI o orders\n```", "SELECT city FROM orders"])
    fake = agent_reply(lambda prompt: next(answers))
    r = await client.post(
        f"/api/services/{svc['id']}/assist-query",
        json={"instruction": "Pokaż miasta z tabeli orders", "text": "", "read_only": True},
    )
    assert r.status_code == 200, r.text
    assert r.json() == {"text": "SELECT city FROM orders", "problems": []}
    first, second = fake.specs[-2:]
    assert "- orders: id (integer)" in first.prompt
    # dane z tabeli nie wychodzą do AI
    assert "Gdynia" not in first.prompt and "tajne-haslo" not in first.prompt
    assert "Nieznane polecenie" in second.prompt


async def test_ai_keeps_the_query_reading_only(client, sample, agent_reply):
    svc = await _service(client)
    agent_reply(lambda prompt: "DELETE FROM orders")
    r = await client.post(
        f"/api/services/{svc['id']}/assist-query",
        json={"instruction": "Usuń wszystko", "text": "", "read_only": True},
    )
    assert r.status_code == 200, r.text
    assert r.json()["problems"] == ["Zapytanie ma tylko czytać dane."]


async def test_ai_helps_without_a_working_system(client, sample, agent_reply):
    svc = await _service(client)

    async def down(*_: Any, **__: Any) -> Any:
        raise RuntimeError("brak połączenia")

    sample.resources = down
    agent_reply(lambda prompt: "SELECT 1")
    r = await client.post(
        f"/api/services/{svc['id']}/assist-query", json={"instruction": "Jedynka", "text": ""}
    )
    assert r.status_code == 200 and r.json()["text"] == "SELECT 1", r.text


async def test_guide_for_ai_is_set_per_system(client, sample, agent_reply):
    listed = (await client.get("/api/services/connectors")).json()["items"][0]
    assert listed["guide"]["pl"].startswith("Pisz jedno polecenie SQL")
    assert listed["guide_custom"] == ""
    bad = await client.put(
        "/api/settings/services.query_guides", json={"value": {"demo.sample": 1}}
    )
    assert bad.status_code == 422
    r = await client.put(
        "/api/settings/services.query_guides",
        json={"value": {"demo.sample": "Zawsze sortuj po mieście."}},
    )
    assert r.status_code == 200, r.text
    listed = (await client.get("/api/services/connectors")).json()["items"][0]
    assert listed["guide_custom"] == "Zawsze sortuj po mieście."
    svc = await _service(client)
    fake = agent_reply(lambda prompt: "SELECT 1")
    await client.post(
        f"/api/services/{svc['id']}/assist-query", json={"instruction": "Jedynka", "text": ""}
    )
    assert "Zawsze sortuj po mieście." in (fake.specs[-1].system_prompt or "")


async def test_admin_changes_catalog_command_for_all_services_of_system(client, sample):
    listed = (await client.get("/api/services/connectors")).json()["items"][0]
    assert listed["catalog"][0]["key"] == "tables" and listed["catalog"][0]["custom"] == ""
    assert listed["commands"]["resources"] == [sample.TABLES]
    url = "/api/services/connectors/demo.sample/catalog"
    bad = await client.put(f"{url}/tables", json={"text": "DELETE FROM orders"})
    assert bad.status_code == 422 and "tylko czytać" in bad.text
    assert (await client.put(f"{url}/inne", json={"text": "SELECT 1"})).status_code == 404
    own = "SELECT name FROM sqlite_master WHERE name LIKE 'o%'"
    r = await client.put(f"{url}/tables", json={"text": f"  {own} "})
    assert r.status_code == 200, r.text
    assert r.json()["catalog"][0]["custom"] == own and r.json()["commands"]["resources"] == [own]
    svc = await _service(client)
    assert (await _call(client, svc, "zasoby", {})).status_code == 200
    assert sample.seen[-1].extra["catalog"] == {"tables": own}
    # ta sama treść co domyślna albo pusta przywraca domyślne
    r = await client.put(f"{url}/tables", json={"text": sample.TABLES})
    assert r.json()["catalog"][0]["custom"] == ""
    await client.get(f"/api/services/{svc['id']}/resources")
    assert sample.seen[-1].extra["catalog"] == {}
