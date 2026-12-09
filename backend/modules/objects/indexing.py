# SPDX-License-Identifier: LicenseRef-ABPM
"""Indeks pól filtrowalnych i unikalnych: filtry i kontrola unikalności idą przez SQL zamiast skanu wszystkich rekordów.

Wartość pola trafia do ``object_record_index`` (tekst w małych literach, liczba osobno), a pola wielokrotnego wyboru dają
po jednym wierszu na opcję. Filtr na polu bez indeksu albo o niepasującej wartości zostaje po stronie Pythona.
"""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import ColumnElement, delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from modules.objects.models import ObjectDef, ObjectRecord, ObjectRecordIndex

#: pola o tych typach da się indeksować (tekst długi i wielokrotny wybór bez unikalności tylko do filtrów „zawiera”)
INDEXABLE = ("text", "textarea", "number", "date", "boolean", "choice", "multi")
MAX_TEXT = 200
BATCH = 500
_NUM = re.compile(r"^-?\d+([.,]\d+)?$")


def indexed_fields(obj: ObjectDef) -> dict[str, dict[str, Any]]:
    """Pola, które mają wiersze w indeksie: filtrowalne albo unikalne (widoczne)."""
    return {
        f["key"]: f
        for f in obj.fields
        if not f.get("hidden")
        and (f.get("filterable") or f.get("unique"))
        and f["type"] in INDEXABLE
    }


def _text(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value).strip().lower()[:MAX_TEXT]


def _rows_for(obj: ObjectDef, rec: ObjectRecord) -> list[ObjectRecordIndex]:
    rows: list[ObjectRecordIndex] = []
    for key, field in indexed_fields(obj).items():
        value = rec.data.get(key)
        if value in (None, "", []):
            continue
        for item in value if isinstance(value, list) else [value]:
            number = (
                float(item)
                if isinstance(item, int | float) and not isinstance(item, bool)
                else None
            )
            rows.append(
                ObjectRecordIndex(
                    record_id=rec.id,
                    object_id=obj.id,
                    field_key=key,
                    text_value=_text(item),
                    num_value=number if field["type"] == "number" else None,
                )
            )
    return rows


async def index_record(s: AsyncSession, obj: ObjectDef, rec: ObjectRecord) -> None:
    """Odświeża wiersze indeksu jednego rekordu (po zapisie albo zmianie)."""
    await s.execute(delete(ObjectRecordIndex).where(ObjectRecordIndex.record_id == rec.id))
    s.add_all(_rows_for(obj, rec))
    await s.flush()


async def drop_record(s: AsyncSession, record_id: str) -> None:
    await s.execute(delete(ObjectRecordIndex).where(ObjectRecordIndex.record_id == record_id))


async def reindex_object(s: AsyncSession, obj: ObjectDef) -> int:
    """Przebudowuje indeks całego obiektu (po zmianie, które pola są filtrowalne albo unikalne). Zwraca liczbę rekordów."""
    await s.execute(delete(ObjectRecordIndex).where(ObjectRecordIndex.object_id == obj.id))
    done = 0
    last: tuple[Any, str] | None = None
    while True:
        stmt = (
            select(ObjectRecord)
            .where(ObjectRecord.object_id == obj.id, ObjectRecord.deleted_at.is_(None))
            .order_by(ObjectRecord.created_at, ObjectRecord.id)
            .limit(BATCH)
        )
        if last is not None:
            stmt = stmt.where(
                (ObjectRecord.created_at > last[0])
                | ((ObjectRecord.created_at == last[0]) & (ObjectRecord.id > last[1]))
            )
        batch = list(await s.scalars(stmt))
        if not batch:
            break
        for rec in batch:
            s.add_all(_rows_for(obj, rec))
        await s.flush()
        done += len(batch)
        last = (batch[-1].created_at, batch[-1].id)
    if s.get_bind().dialect.name == "postgresql":
        # po masowym zapisie planista PostgreSQL nie ma statystyk i wybiera zły plan (sekundy zamiast milisekund)
        await s.execute(text("ANALYZE object_record_index"))
    return done


def _like(needle: str) -> str:
    return "%" + needle.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _sub(obj: ObjectDef, key: str, *conds: ColumnElement[bool]) -> Any:
    return select(ObjectRecordIndex.record_id).where(
        ObjectRecordIndex.object_id == obj.id, ObjectRecordIndex.field_key == key, *conds
    )


def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    if isinstance(value, str) and _NUM.match(value.strip()):
        return float(value.strip().replace(",", "."))
    return None


def clause_for(obj: ObjectDef, field: str, op: str, value: Any) -> ColumnElement[bool] | None:
    """Warunek SQL dla jednego filtra albo ``None`` (filtr zostaje po stronie Pythona)."""
    spec = indexed_fields(obj).get(field)
    if spec is None or value is None or value == "":
        return None
    is_number = spec["type"] == "number"
    idx = ObjectRecordIndex
    if op == "contains":
        return ObjectRecord.id.in_(
            _sub(obj, field, idx.text_value.like(_like(_text(value)), escape="\\"))
        )
    if op in ("eq", "ne"):
        if is_number:
            n = _number(value)
            if n is None:
                return None
            inner = _sub(obj, field, idx.num_value == n)
        else:
            inner = _sub(obj, field, idx.text_value == _text(value))
        return ObjectRecord.id.in_(inner) if op == "eq" else ObjectRecord.id.not_in(inner)
    cond: ColumnElement[bool]
    if is_number:
        n = _number(value)
        if n is None:
            return None
        cond = {
            "gt": idx.num_value > n,
            "gte": idx.num_value >= n,
            "lt": idx.num_value < n,
            "lte": idx.num_value <= n,
        }[op]
    elif spec["type"] == "date":
        d = _text(value)
        cond = {
            "gt": idx.text_value > d,
            "gte": idx.text_value >= d,
            "lt": idx.text_value < d,
            "lte": idx.text_value <= d,
        }[op]
    else:
        return None
    return ObjectRecord.id.in_(_sub(obj, field, cond))


async def find_by_value(
    s: AsyncSession, obj: ObjectDef, key: str, value: Any, except_id: str | None
) -> list[str]:
    """Id żywych rekordów o tej samej wartości pola (kontrola unikalności bez skanu). Wymaga indeksu pola."""
    stmt = (
        select(ObjectRecord.id)
        .where(
            ObjectRecord.object_id == obj.id,
            ObjectRecord.deleted_at.is_(None),
            ObjectRecord.id.in_(_sub(obj, key, ObjectRecordIndex.text_value == _text(value))),
        )
        .limit(5)
    )
    if except_id:
        stmt = stmt.where(ObjectRecord.id != except_id)
    return list(await s.scalars(stmt))
