# SPDX-License-Identifier: LicenseRef-ABPM
"""Przejścia wartości, listy zależne, typy obiektu i reguły walidacji przy zapisie rekordu."""

from __future__ import annotations

from typing import Any

import pytest

from modules.objects import formula

FLOW = {
    "edges": [
        {"source": "A", "target": "B"},
        {"source": "A", "target": "C"},
        {"source": "C", "target": "B"},
    ],
    "start": ["A"],
}


async def _object(client, fields: list[dict[str, Any]], name: str = "Zlecenie") -> dict:
    r = await client.post("/api/objects", json={"name": name, "fields": fields})
    assert r.status_code == 201, r.text
    return r.json()


async def _save(client, obj: dict, data: dict, record_id: str = ""):
    base = f"/api/objects/{obj['id']}/records"
    if record_id:
        return await client.put(f"{base}/{record_id}", json={"data": data})
    return await client.post(base, json={"data": data})


def _codes(response) -> list[str]:
    return [i["code"] for i in response.json()["error"]["issues"]]


async def test_transitions_allow_only_drawn_arrows(client):
    obj = await _object(
        client,
        [
            {"label": "Status", "type": "choice", "options": list("ABCD"), "transitions": FLOW},
            {"label": "Uwagi"},
        ],
    )
    late = await _save(client, obj, {"status": "C"})
    assert late.status_code == 422 and _codes(late) == ["objects.bad_transition"]
    rec = (await _save(client, obj, {"status": "A"})).json()
    assert (await _save(client, obj, {"status": "D"}, rec["id"])).status_code == 422
    assert (await _save(client, obj, {"status": "C"}, rec["id"])).status_code == 200
    back = await _save(client, obj, {"status": "A"}, rec["id"])
    assert back.status_code == 422 and "„B”" in back.json()["error"]["issues"][0]["message"]
    # inne pola dalej się edytują, a pusta wartość na nowym rekordzie jest dozwolona
    assert (await _save(client, obj, {"uwagi": "x"}, rec["id"])).status_code == 200
    assert (await _save(client, obj, {"uwagi": "pusty"})).status_code == 201


async def test_dependent_picklists_chain_and_required_without_options(client):
    obj = await _object(
        client,
        [
            {"label": "A", "type": "choice", "options": ["A1", "A2", "A3"]},
            {
                "label": "B",
                "type": "choice",
                "required": True,
                "options": ["B1", "B2", "B3"],
                "controlled_by": "a",
                "dependency": {"A1": ["B1", "B2"], "A2": ["B3"]},
            },
            {
                "label": "C",
                "type": "multi",
                "options": ["C1", "C2"],
                "controlled_by": "b",
                "dependency": {"B2": ["C1", "C2"]},
            },
        ],
    )
    bad = await _save(client, obj, {"a": "A1", "b": "B3"})
    assert bad.status_code == 422 and bad.json()["error"]["issues"][0]["path"] == "data.b"
    assert (await _save(client, obj, {"a": "A1", "b": "B1", "c": ["C1"]})).status_code == 422
    rec = await _save(client, obj, {"a": "A1", "b": "B2", "c": ["C1", "C2"]})
    assert rec.status_code == 201, rec.text
    # zmiana sterującego bez zmiany zależnego jest sprawdzana
    moved = await _save(client, obj, {"a": "A2"}, rec.json()["id"])
    assert moved.status_code == 422 and _codes(moved) == ["objects.value_not_allowed"]
    # A3 nie ma żadnej opcji B, więc „wymagane” nie blokuje
    assert (await _save(client, obj, {"a": "A3"})).status_code == 201
    assert (await _save(client, obj, {"a": "A1"})).status_code == 422


async def test_dependency_rejects_loops_and_drops_removed_values(client):
    loop = await client.post(
        "/api/objects",
        json={
            "name": "Pętla",
            "fields": [
                {
                    "key": "a",
                    "label": "A",
                    "type": "choice",
                    "options": ["x"],
                    "controlled_by": "b",
                },
                {
                    "key": "b",
                    "label": "B",
                    "type": "choice",
                    "options": ["y"],
                    "controlled_by": "a",
                },
            ],
        },
    )
    assert loop.status_code == 422
    obj = await _object(
        client,
        [
            {"label": "A", "type": "choice", "options": [{"label": "Jeden"}]},
            {
                "label": "B",
                "type": "choice",
                "options": [{"label": "Dwa"}, {"label": "Trzy"}],
                "controlled_by": "a",
                "dependency": {"Jeden": ["Dwa", "nie ma"], "obca": ["Trzy"]},
            },
        ],
    )
    assert obj["fields"][1]["dependency"] == {"jeden": ["dwa"]}


async def test_record_type_narrows_picklists(client):
    obj = await _object(
        client,
        [
            {
                "key": "object_type",
                "label": "Typ",
                "type": "choice",
                "record_type": True,
                "options": [{"label": "Firma"}, {"label": "Osoba"}],
                "type_values": {"Firma": {"segment": ["Duzy"]}},
            },
            {
                "label": "Segment",
                "type": "choice",
                "options": [{"label": "Duzy"}, {"label": "Maly"}],
            },
        ],
    )
    assert obj["fields"][0]["type_values"] == {"firma": {"segment": ["duzy"]}}
    bad = await _save(client, obj, {"object_type": "firma", "segment": "maly"})
    assert bad.status_code == 422
    assert (
        await _save(client, obj, {"object_type": "osoba", "segment": "maly"})
    ).status_code == 201
    assert (await _save(client, obj, {"segment": "maly"})).status_code == 201


async def test_validation_rule_blocks_with_own_translated_message(client):
    obj = await _object(
        client,
        [
            {"label": "Status", "type": "choice", "options": ["nowe", "zamkniete"]},
            {"label": "Powod"},
        ],
    )
    url = f"/api/objects/{obj['id']}/rules"
    rule = {
        "name": "Powód zamknięcia",
        "formula": 'status == "zamkniete" and blank(powod)',
        "message": "Podaj powód zamknięcia.",
        "field": "powod",
    }
    saved = await client.put(url, json={"rules": [rule]})
    assert saved.status_code == 200, saved.text
    key = saved.json()["rules"][0]["key"]
    assert saved.json()["has_unpublished_changes"] is False
    bad = await _save(client, obj, {"status": "zamkniete"})
    assert bad.status_code == 422
    assert bad.json()["error"]["message"] == "Podaj powód zamknięcia."
    assert bad.json()["error"]["issues"][0]["path"] == "data.powod"
    put = await client.put(
        f"/api/translations/fields/en?ref=object:{obj['id']}:rule:{key}",
        json={"value": "Give the closing reason."},
    )
    assert put.status_code in (200, 204), put.text
    english = await client.post(
        f"/api/objects/{obj['id']}/records",
        json={"data": {"status": "zamkniete"}},
        headers={"Accept-Language": "en"},
    )
    assert english.json()["error"]["message"] == "Give the closing reason."
    ok = await _save(client, obj, {"status": "zamkniete", "powod": "gotowe"})
    assert ok.status_code == 201
    off = await client.put(url, json={"rules": [{**rule, "key": key, "active": False}]})
    assert off.status_code == 200
    assert (await _save(client, obj, {"status": "zamkniete"})).status_code == 201


async def test_rules_see_previous_values_and_survive_spec_save(client):
    obj = await _object(client, [{"label": "Kwota", "type": "number"}])
    rule = {
        "name": "Bez obniżek",
        "formula": "not is_new and kwota < old(kwota)",
        "message": "Nie wolno obniżać.",
    }
    await client.put(f"/api/objects/{obj['id']}/rules", json={"rules": [rule]})
    rec = (await _save(client, obj, {"kwota": 10})).json()
    assert (await _save(client, obj, {"kwota": 5}, rec["id"])).status_code == 422
    assert (await _save(client, obj, {"kwota": 11}, rec["id"])).status_code == 200
    # zapis pól bez ``rules`` nie rusza reguł, a usunięte pole je wyłącza zamiast blokować zapis
    renamed = await client.put(
        f"/api/objects/{obj['id']}", json={"name": "Zlecenie", "fields": [{"label": "Inne"}]}
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["rules"][0]["problem"]
    assert (await _save(client, obj, {"inne": "x"})).status_code == 201
    export = (await client.get(f"/api/objects/{obj['id']}/export")).json()
    assert export["rules"][0]["active"] is False


async def test_formula_check_reports_problems(client):
    obj = await _object(client, [{"label": "Kwota", "type": "number"}])
    url = f"/api/objects/{obj['id']}/rules/check"
    for source, fine in [("kwota > 1", True), ("brak > 1", False), ("kwota =", False)]:
        error = (await client.post(url, json={"formula": source})).json()["error"]
        assert (error == "") is fine, (source, error)
    bad = await client.put(
        f"/api/objects/{obj['id']}/rules",
        json={"rules": [{"name": "x", "formula": "brak > 1", "message": "m"}]},
    )
    assert bad.status_code == 422


@pytest.mark.parametrize(
    ("source", "data", "expected"),
    [
        ('status == "a" and kwota > 10', {"status": "a", "kwota": 11}, True),
        ("kwota > 10", {"kwota": None}, False),
        ("kwota + 1 > 1", {"kwota": None}, False),
        ("blank(tekst)", {"tekst": "  "}, True),
        ('"x" in tagi', {"tagi": ["x", "y"]}, True),
        ("1 < kwota < 5", {"kwota": 3}, True),
        ("days(od, do) > 7", {"od": "2027-01-01", "do": "2027-01-20"}, True),
        ('contains(tekst, "ALA")', {"tekst": "Ala ma"}, True),
    ],
)
def test_formula_values(source, data, expected):
    parsed = formula.parse(source)
    assert formula.evaluate(parsed, formula.Context(data, None)) is expected


@pytest.mark.parametrize(
    "source",
    [
        "__import__('os')",
        "a.b",
        "a[0]",
        "2 ** 100",
        "[x for x in a]",
        "lambda: 1",
        "a is None",
        "f'{a}'",
        "len(a, b)",
        "",
    ],
)
def test_formula_rejects(source):
    with pytest.raises(formula.FormulaError):
        formula.parse(source)


def test_formula_does_not_repeat_text():
    with pytest.raises(formula.FormulaError):
        formula.evaluate(formula.parse('"a" * 1000000000 == ""'), formula.Context({}, None))


async def test_record_type_key_is_fixed_and_required_type_has_a_default(client):
    kind = {
        "key": "moj_klucz",
        "label": "Typ",
        "type": "choice",
        "record_type": True,
        "required": True,
        "options": [{"label": "Firma"}, {"label": "Osoba"}],
    }
    obj = await _object(client, [kind, {"label": "Opis"}])
    field = obj["fields"][0]
    assert field["key"] == "object_type" and field["default_type"] == "firma"
    r = await _save(client, obj, {"opis": "x"})
    assert r.status_code == 201 and r.json()["data"]["object_type"] == "firma"
    chosen = await _object(client, [{**kind, "default_type": "Osoba"}], "Inny")
    assert chosen["fields"][0]["default_type"] == "osoba"
    optional = await _object(client, [{**kind, "required": False}], "Trzeci")
    assert "default_type" not in optional["fields"][0]


async def test_rule_built_from_conditions(client):
    obj = await _object(
        client,
        [{"label": "Status", "type": "choice", "options": ["A", "D"]}, {"label": "Opis"}],
    )
    when = {
        "op": "and",
        "items": [
            {"field": "status", "op": "eq", "value": "D"},
            {"field": "opis", "op": "empty"},
        ],
    }
    rule = {"name": "Opis przy D", "message": "Podaj opis.", "when": when}
    r = await client.put(f"/api/objects/{obj['id']}/rules", json={"rules": [rule]})
    assert r.status_code == 200, r.text
    bad = await _save(client, obj, {"status": "D"})
    assert bad.status_code == 422 and _codes(bad) == ["objects.rule"]
    assert (await _save(client, obj, {"status": "D", "opis": "x"})).status_code == 201
    assert (await _save(client, obj, {"status": "A"})).status_code == 201
    none = {"name": "Pusta", "message": "x", "when": {"op": "and", "items": []}}
    r = await client.put(f"/api/objects/{obj['id']}/rules", json={"rules": [none]})
    assert r.status_code == 422
