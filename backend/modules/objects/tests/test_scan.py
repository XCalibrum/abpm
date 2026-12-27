# SPDX-License-Identifier: LicenseRef-ABPM
"""Filtr po polu bez indeksu liczony w SQL musi dawać to samo co dopasowanie w pamięci (``records.matches``)."""

from __future__ import annotations

from modules import identity
from modules.objects import records, scan
from modules.objects.models import ObjectDef, ObjectRecord

FIELDS = [
    {"key": "tekst", "label": "Tekst", "type": "text"},
    {"key": "liczba", "label": "Liczba", "type": "number"},
    {"key": "data", "label": "Data", "type": "date"},
    {"key": "zgoda", "label": "Zgoda", "type": "boolean"},
    {"key": "wybor", "label": "Wybór", "type": "choice", "options": []},
    {"key": "tagi", "label": "Tagi", "type": "multi", "options": []},
    {"key": "kto", "label": "Kto", "type": "reference"},
]
ROWS = [
    {"tekst": "Łódź Bałuty", "liczba": 7, "data": "2026-01-05", "zgoda": True, "wybor": "A"},
    {"tekst": "łódź", "liczba": 7.5, "data": "2026-02-01", "zgoda": False, "tagi": ["vip"]},
    {"tekst": "  Gdańsk ", "liczba": 100, "tagi": ["VIP", "nowy"], "kto": "r-1"},
    {"tekst": "50% taniej_dziś", "liczba": -3, "data": "2025-12-31", "wybor": "b", "tagi": []},
    {"tekst": "", "liczba": 0},
    {"tekst": None, "liczba": None, "data": None, "zgoda": None, "tagi": None},
    {},
]
VALUES: dict[str, list[object]] = {
    "tekst": ["łódź", "ŁÓDŹ", "gdańsk", " Gdańsk", "ódź", "%", "_", "", "zzz", 7, True],
    "liczba": [7, 7.0, 7.5, "7", "7.5", "100", 0, "abc", -3, ""],
    "data": ["2026-01-05", "2026-01", "2025-12-31", ""],
    "zgoda": [True, False, "true", "TRUE", "tru"],
    "wybor": ["a", "A", "b", ""],
    "tagi": ["vip", "VIP", "ip", "nowy", "zzz"],
    "kto": ["r-1", "R-1", "r-"],
}
OPS = ("eq", "ne", "gt", "gte", "lt", "lte", "contains")


async def _seed(db) -> ObjectDef:
    async with db.sessionmaker() as s:
        s.add(identity.User(id="u1", username="u1", display_name="U"))
        await s.flush()
        obj = ObjectDef(
            id="o1", key="o1", name="O", fields=FIELDS, published_fields=FIELDS, owner_id="u1"
        )
        s.add(obj)
        await s.flush()
        for i, data in enumerate(ROWS):
            s.add(
                ObjectRecord(id=f"r{i}", object_id="o1", def_version=1, data=data, created_by="u1")
            )
        await s.commit()
    return obj


async def test_sql_scan_matches_python(db):
    obj = await _seed(db)
    in_sql = 0
    async with db.sessionmaker() as s:
        dialect = s.get_bind().dialect.name
        for field, values in VALUES.items():
            for op in OPS:
                for value in values:
                    flt = [records.Filter(field=field, op=op, value=value)]
                    tree = records.as_tree(flt)
                    if scan.clause(obj, tree.items[0], dialect) is None:
                        continue
                    in_sql += 1
                    rows, total = await records.query_records(s, obj, filters=flt, limit=100)
                    expected = {f"r{i}" for i, d in enumerate(ROWS) if records.matches(tree, d)}
                    assert {r.id for r in rows} == expected, (field, op, value)
                    assert total == len(expected)
    assert in_sql > 150  # filtry naprawdę liczy baza, nie Python


async def test_groups_and_sort_in_sql(db):
    obj = await _seed(db)
    tree = records.FilterGroup.model_validate(
        {
            "op": "or",
            "items": [
                {"field": "tekst", "op": "contains", "value": "łódź"},
                {
                    "op": "and",
                    "items": [
                        {"field": "liczba", "op": "gt", "value": 50},
                        {"field": "tagi", "op": "eq", "value": "nowy"},
                    ],
                },
            ],
        }
    )
    async with db.sessionmaker() as s:
        assert scan.clause(obj, tree, s.get_bind().dialect.name) is not None
        rows, total = await records.query_records(s, obj, filters=tree, sort="liczba", limit=2)
        assert [r.id for r in rows] == ["r0", "r1"] and total == 3


def test_confidential_and_file_fields_stay_in_python():
    obj = ObjectDef(
        fields=[
            {"key": "p", "label": "P", "type": "text", "confidential": True},
            {"key": "f", "label": "F", "type": "file"},
        ]
    )
    for key in ("p", "f"):
        cond = records.as_tree([records.Filter(field=key, op="contains", value="x")]).items[0]
        assert scan.clause(obj, cond, "sqlite") is None
