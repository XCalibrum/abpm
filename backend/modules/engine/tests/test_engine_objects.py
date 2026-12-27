# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

from modules.engine.tests.test_engine import (
    _agent,
    _complete,
    _edge,
    _end,
    _process,
    _run,
    _start,
)

OBJECT = {
    "name": "Klient",
    "fields": [
        {"label": "Nazwa firmy", "type": "text", "required": True, "unique": True},
        {"label": "Obrót", "type": "number"},
    ],
}
FORM = {
    "sections": [
        {"fields": [{"label": "Firma", "type": "text"}, {"label": "Obrót", "type": "number"}]}
    ]
}


async def _pub(client, pid: str) -> None:
    """Publikuje szkic (przebiegi i wyzwalacze działają tylko na opublikowanej wersji); bez błędu, gdy nie ma zmian."""
    await client.post(f"/api/processes/{pid}/publish", json={})


def _spec(agent: str, object_id: str, save: dict, extra_steps: list[dict] | None = None) -> dict:
    return {
        "name": "Zapis do obiektu",
        "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
        "steps": [
            {"id": "dane", "pool": "system", "kind": "manual", "title": "Dane", "form": FORM},
            {
                "id": "zapis",
                "pool": "system",
                "kind": "object_save",
                "title": "Zapis",
                "object_id": object_id,
                **save,
            },
            *(extra_steps or []),
            _end(),
        ],
        "edges": [
            _edge(1, "dane", "zapis"),
            _edge(2, "zapis", extra_steps[0]["id"] if extra_steps else "end"),
            *([_edge(3, extra_steps[0]["id"], "end")] if extra_steps else []),
        ],
        "start": "dane",
    }


async def _object(client) -> str:
    r = await client.post("/api/objects", json=OBJECT)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _records(client, oid: str) -> list[dict]:
    return (await client.get(f"/api/objects/{oid}/records?sort=nazwa_firmy")).json()["items"]


async def test_process_saves_form_values_to_object_and_reads_them_back(client, container):
    oid = await _object(client)
    agent = await _agent(client, "Agent")
    read = {
        "id": "odczyt",
        "pool": "system",
        "kind": "object_read",
        "title": "Odczyt",
        "object_id": oid,
        "record_filters": [{"field": "obrot", "op": "gte", "value": "100"}],
    }
    save = {"record_map": {"nazwa_firmy": "field:dane.firma", "obrot": "field:dane.obrot"}}
    pid = await _process(client, _spec(agent, oid, save, [read]))
    for firma, obrot in (("Acme", "500"), ("Mała", "5")):
        run_id = await _start(client, container, pid)
        [task] = (await _run(client, run_id))["tasks"]
        await _complete(client, container, task, run_id, values={"firma": firma, "obrot": obrot})
        run = await _run(client, run_id)
        assert run["status"] == "succeeded", run
    rows = await _records(client, oid)
    assert [r["data"] for r in rows] == [
        {"nazwa_firmy": "Acme", "obrot": 500},
        {"nazwa_firmy": "Mała", "obrot": 5},
    ]
    assert rows[0]["created_by"].startswith("run:")
    text = " ".join(s["output"] or "" for s in run["steps"])
    assert "Zapisano do obiektu „Klient”: 1 rekordów (nowych 1" in text
    assert "1 z 1 rekordów" in text and "abpm-table" in text and "Acme" in text


async def test_later_step_reads_fields_of_saved_record(client, container):
    """Krok zapisu do obiektu daje pola zapisanego rekordu: ``field:zapis.pole`` w dalszych krokach."""
    oid = await _object(client)
    agent = await _agent(client, "Agent")
    read = {
        "id": "odczyt",
        "pool": "system",
        "kind": "object_read",
        "title": "Odczyt",
        "object_id": oid,
        "record_filters": [
            {"field": "nazwa_firmy", "op": "eq", "value": "field:zapis.nazwa_firmy"}
        ],
    }
    save = {"record_map": {"nazwa_firmy": "field:dane.firma", "obrot": "field:dane.obrot"}}
    pid = await _process(client, _spec(agent, oid, save, [read]))
    for firma in ("Acme", "Beta"):
        run_id = await _start(client, container, pid)
        [task] = (await _run(client, run_id))["tasks"]
        await _complete(client, container, task, run_id, values={"firma": firma, "obrot": "7"})
        run = await _run(client, run_id)
        assert run["status"] == "succeeded", run
    text = " ".join(s["output"] or "" for s in run["steps"])
    assert "1 z 1 rekordów" in text and "Beta" in text and "Acme" not in text


async def test_read_with_filter_tree_and_source_values(client, container):
    oid = await _object(client)
    agent = await _agent(client, "Agent")
    read = {
        "id": "odczyt",
        "pool": "system",
        "kind": "object_read",
        "title": "Odczyt",
        "object_id": oid,
        # obrót ≥ 100 LUB (nazwa = firma z formularza I obrót < 10)
        "record_filters": {
            "op": "or",
            "items": [
                {"field": "obrot", "op": "gte", "value": "const:100"},
                {
                    "op": "and",
                    "items": [
                        {"field": "nazwa_firmy", "op": "eq", "value": "field:dane.firma"},
                        {"field": "obrot", "op": "lt", "value": "const:10"},
                    ],
                },
            ],
        },
    }
    save = {"record_map": {"nazwa_firmy": "field:dane.firma", "obrot": "field:dane.obrot"}}
    pid = await _process(client, _spec(agent, oid, save, [read]))
    for firma, obrot in (("Acme", "500"), ("Średnia", "50"), ("Mała", "5")):
        run_id = await _start(client, container, pid)
        [task] = (await _run(client, run_id))["tasks"]
        await _complete(client, container, task, run_id, values={"firma": firma, "obrot": obrot})
        run = await _run(client, run_id)
        assert run["status"] == "succeeded", run
    text = " ".join(s["output"] or "" for s in run["steps"])
    assert "2 z 2 rekordów" in text and "Mała" in text and "Średnia" not in text


async def test_upsert_updates_existing_record_by_unique_field(client, container):
    oid = await _object(client)
    agent = await _agent(client, "Agent")
    save = {
        "record_mode": "upsert",
        "record_key": "nazwa_firmy",
        "record_map": {"nazwa_firmy": "field:dane.firma", "obrot": "field:dane.obrot"},
    }
    pid = await _process(client, _spec(agent, oid, save))
    for obrot in ("10", "20"):
        run_id = await _start(client, container, pid)
        [task] = (await _run(client, run_id))["tasks"]
        await _complete(client, container, task, run_id, values={"firma": "Acme", "obrot": obrot})
    rows = await _records(client, oid)
    assert len(rows) == 1 and rows[0]["data"]["obrot"] == 20


async def test_validation_error_fails_step_with_readable_message_and_saves_nothing(
    client, container
):
    oid = await _object(client)
    agent = await _agent(client, "Agent")
    save = {"record_map": {"nazwa_firmy": "const:", "obrot": "field:dane.obrot"}}
    pid = await _process(client, _spec(agent, oid, save))
    run_id = await _start(client, container, pid)
    [task] = (await _run(client, run_id))["tasks"]
    await _complete(client, container, task, run_id, values={"firma": "X", "obrot": "7"})
    run = await _run(client, run_id)
    assert run["status"] == "failed" and "Nazwa firmy" in run["error"]
    assert await _records(client, oid) == []


async def test_process_without_valid_object_mapping_is_not_ready(client):
    oid = await _object(client)
    agent = await _agent(client, "Agent")
    pid = (await client.post("/api/processes", json={"name": "Brak mapowania"})).json()["id"]
    spec = _spec(agent, oid, {"record_map": {}})
    r = await client.put(f"/api/processes/{pid}", json=spec)
    await _pub(client, pid)
    assert r.status_code == 200 and not r.json()["ready"]
    codes = {i["code"] for i in r.json()["issues"]}
    assert "processes.object_map" in codes or any("object_map" in c for c in codes)
    bad = _spec(agent, oid, {"record_map": {"nazwa_firmy": "field:nie_ma.x"}})
    r = await client.put(f"/api/processes/{pid}", json=bad)
    await _pub(client, pid)
    assert not r.json()["ready"]


CONTACT = {
    "name": "Kontakt",
    "fields": [
        {"label": "Nazwisko", "type": "text", "required": True},
        {"label": "Telefon", "type": "text", "filterable": True},
        {"label": "E-mail", "type": "text", "filterable": True},
    ],
}
CONTACT_FORM = {
    "sections": [
        {
            "fields": [
                {"label": "Nazwisko", "type": "text"},
                {"label": "Telefon", "type": "text"},
                {"label": "E-mail", "type": "text"},
            ]
        }
    ]
}


async def test_upsert_matches_by_phone_then_email_and_creates_when_none(client, container):
    oid = (await client.post("/api/objects", json=CONTACT)).json()["id"]
    agent = await _agent(client, "Agent")
    save = {
        "record_mode": "upsert",
        "record_key": "telefon",
        "record_keys": ["e_mail"],
        "record_map": {
            "nazwisko": "field:dane.nazwisko",
            "telefon": "field:dane.telefon",
            "e_mail": "field:dane.e_mail",
        },
    }
    spec = _spec(agent, oid, save)
    spec["steps"][0]["form"] = CONTACT_FORM
    pid = await _process(client, spec)
    cases = [
        {"nazwisko": "Kowalski", "telefon": "111", "e_mail": "k@x.pl"},
        {"nazwisko": "Kowalski J.", "telefon": "111", "e_mail": "inny@x.pl"},  # telefon
        {"nazwisko": "Kowalski Jan", "telefon": "999", "e_mail": "inny@x.pl"},  # e-mail
        {"nazwisko": "Nowak", "telefon": "222", "e_mail": "n@x.pl"},  # nowy
    ]
    for values in cases:
        run_id = await _start(client, container, pid)
        [task] = (await _run(client, run_id))["tasks"]
        await _complete(client, container, task, run_id, values=values)
        assert (await _run(client, run_id))["status"] == "succeeded"
    rows = (await client.get(f"/api/objects/{oid}/records?sort=nazwisko")).json()["items"]
    assert [r["data"]["nazwisko"] for r in rows] == ["Kowalski Jan", "Nowak"]


def _object_form(**element):
    field = {"label": "Klient", "type": "object", **element}
    return {"sections": [{"fields": [field]}]}


async def test_manual_object_form_shows_records_and_saves_corrections(client, container):
    oid = await _object(client)
    agent = await _agent(client, "Agent")
    for firma, obrot in (("Acme", 500), ("Beta", 50)):
        r = await client.post(
            f"/api/objects/{oid}/records", json={"data": {"nazwa_firmy": firma, "obrot": obrot}}
        )
        assert r.status_code == 201, r.text
    spec = {
        "name": "Sprawdzenie",
        "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
        "steps": [
            {
                "id": "odczyt",
                "pool": "system",
                "kind": "object_read",
                "title": "Odczyt",
                "object_id": oid,
            },
            {
                "id": "sprawdz",
                "pool": "system",
                "kind": "manual",
                "title": "Sprawdź dane",
                "form": _object_form(object_id=oid, records_from="odczyt"),
            },
            _end(),
        ],
        "edges": [_edge(1, "odczyt", "sprawdz"), _edge(2, "sprawdz", "end")],
        "start": "odczyt",
    }
    pid = await _process(client, spec)
    run_id = await _start(client, container, pid)
    [task] = (await _run(client, run_id))["tasks"]
    payload = task["prefill"]["klient"]
    assert payload["object"] == "Klient" and len(payload["records"]) == 2
    assert {f["key"] for f in payload["fields"]} >= {"nazwa_firmy", "obrot"}
    beta = next(r for r in payload["records"] if r["data"]["nazwa_firmy"] == "Beta")
    await _complete(
        client, container, task, run_id, values={"klient": {beta["id"]: {"obrot": "75"}}}
    )
    run = await _run(client, run_id)
    assert run["status"] == "succeeded", run
    rec = (await client.get(f"/api/objects/{oid}/records/{beta['id']}")).json()
    assert rec["data"]["obrot"] == 75
    out = " ".join(s["output"] or "" for s in run["steps"])
    assert "poprawki zapisane w obiekcie: obrot: 50 → 75" in out
    logs = (await client.get("/api/audit", params={"action": "object_record.correct"})).json()
    entry = next(i for i in logs["items"] if i["target_id"] == beta["id"])
    assert entry["data"]["changes"]["obrot"] == {"old": 50, "new": "75"} and entry["actor_id"]


async def test_object_form_needs_record_source(client):
    agent = await _agent(client, "Agent")
    oid = await _object(client)
    spec = {
        "name": "Bez rekordów",
        "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
        "steps": [
            {
                "id": "sprawdz",
                "pool": "system",
                "kind": "manual",
                "title": "Sprawdź",
                "form": _object_form(object_id=oid),
            },
            _end(),
        ],
        "edges": [_edge(1, "sprawdz", "end")],
        "start": "sprawdz",
    }
    pid = (await client.post("/api/processes", json={"name": spec["name"]})).json()["id"]
    r = await client.put(f"/api/processes/{pid}", json=spec)
    codes = {i["code"] for i in r.json()["issues"]}
    assert "processes.object_element_records" in codes and "processes.manual_form" not in codes


async def test_object_element_selects_records_for_instance(client, container):
    """Warunki z wartością z wejścia wybierają rekordy danej instancji, stary ``object_form`` migruje się."""
    oid = await _object(client)
    agent = await _agent(client, "Agent")
    for firma in ("Acme", "Beta"):
        await client.post(f"/api/objects/{oid}/records", json={"data": {"nazwa_firmy": firma}})
    spec = {
        "name": "Wybrana firma",
        "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
        "steps": [
            {
                "id": "sprawdz",
                "pool": "system",
                "kind": "manual",
                "title": "Sprawdź",
                "object_form": {
                    "object_id": oid,
                    "key_field": "nazwa_firmy",
                    "key_source": "const:Beta",
                },
            },
            _end(),
        ],
        "edges": [_edge(1, "sprawdz", "end")],
        "start": "sprawdz",
    }
    pid = await _process(client, spec)
    run_id = await _start(client, container, pid)
    [task] = (await _run(client, run_id))["tasks"]
    [record] = task["prefill"]["obiekt"]["records"]
    assert record["data"]["nazwa_firmy"] == "Beta"


async def test_step_read_leaves_access_trail_for_each_record(client, container):
    """Krok „Odczytaj rekordy” zostawia wpis ``object_record.read`` z przebiegiem procesu, widoczny w historii dostępu."""
    oid = await _object(client)
    agent = await _agent(client, "Agent")
    read = {
        "id": "odczyt",
        "pool": "system",
        "kind": "object_read",
        "title": "Odczyt",
        "object_id": oid,
        "record_filters": [{"field": "obrot", "op": "gte", "value": "100"}],
    }
    save = {"record_map": {"nazwa_firmy": "field:dane.firma", "obrot": "field:dane.obrot"}}
    pid = await _process(client, _spec(agent, oid, save, [read]))
    run_id = await _start(client, container, pid)
    [task] = (await _run(client, run_id))["tasks"]
    await _complete(client, container, task, run_id, values={"firma": "Acme", "obrot": "500"})
    [record] = await _records(client, oid)
    access = (await client.get(f"/api/objects/{oid}/records/{record['id']}/access")).json()
    reads = [e for e in access["items"] if e["action"] == "object_record.read"]
    assert len(reads) == 1, access
    assert reads[0]["run_id"] == run_id
    assert reads[0]["actor_type"] == "agent"
    assert reads[0]["data"]["via"] == "step" and reads[0]["data"]["process"]


async def test_object_element_says_when_it_shows_only_part(client, container):
    oid = await _object(client)
    agent = await _agent(client, "Agent")
    for n in range(52):
        r = await client.post(
            f"/api/objects/{oid}/records",
            json={"data": {"nazwa_firmy": f"Firma {n}", "obrot": n + 1}},
        )
        assert r.status_code == 201, r.text
    element = _object_form(object_id=oid, filters=[{"field": "obrot", "op": "gt", "value": 0}])
    spec = {
        "name": "Część rekordów",
        "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
        "steps": [
            {
                "id": "sprawdz",
                "pool": "system",
                "kind": "manual",
                "title": "Sprawdź",
                "form": element,
            },
            _end(),
        ],
        "edges": [_edge(1, "sprawdz", "end")],
        "start": "sprawdz",
    }
    pid = await _process(client, spec)
    run_id = await _start(client, container, pid)
    [task] = (await _run(client, run_id))["tasks"]
    payload = task["prefill"]["klient"]
    assert len(payload["records"]) == 50 and payload["total"] == 52
    await _complete(client, container, task, run_id, values={})
    out = " ".join(s["output"] or "" for s in (await _run(client, run_id))["steps"])
    assert "tylko 50 z 52 rekordów" in out
