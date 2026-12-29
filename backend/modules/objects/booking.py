# SPDX-License-Identifier: LicenseRef-ABPM
"""Rezerwacje bez nakładania (``Booking`` w definicji obiektu), sprawdzane przy każdym zapisie rekordu.

Równoczesne zapisy: przed szukaniem zajętych terminów zapis „dotyka” wiersza definicji obiektu. W SQLite bierze
tym blokadę zapisu, w PostgreSQL blokadę wiersza, więc druga transakcja czeka do zatwierdzenia pierwszej i dopiero
potem widzi zajęte terminy. Daty i daty z godziną to napisy ISO, więc porównują się jak czas.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Issue, ValidationFailed
from app.core.filter_expr import Condition, FilterGroup
from modules.objects import records
from modules.objects.models import ObjectDef
from modules.objects.service import booking_of


def _fail(code: str, message: str, path: str) -> ValidationFailed:
    return ValidationFailed(message, [Issue(code, message, f"data.{path}")])


def overlap(
    start_field: str, end_field: str, start: str, end: str, *, timed: bool
) -> list[Condition | FilterGroup]:
    """Warunki na rekordy zajmujące czas od ``start`` do ``end`` (``end`` puste = sam początek). Data z godziną:
    przedział bez końca, więc wizyta 10:00 do 10:30 i 10:30 do 11:00 się nie nakładają. Same daty: oba dni włącznie.
    Rekord bez końca zajmuje swój początek."""
    last = end or start
    if timed and end:
        head = Condition(field=start_field, op="lt", value=last)
    else:
        head = Condition(field=start_field, op="lte", value=last)
    tail: list[Condition | FilterGroup] = [
        Condition(field=start_field, op="gte" if end or not timed else "eq", value=start)
    ]
    if end_field:
        tail.insert(0, Condition(field=end_field, op="gt" if timed else "gte", value=start))
    return [head, FilterGroup.model_construct(op="or", items=tail)]


def timed(obj: ObjectDef, key: str) -> bool:
    return any(f["key"] == key and f.get("date_format") == "datetime" for f in obj.fields)


async def check(
    s: AsyncSession,
    obj: ObjectDef,
    data: dict[str, Any],
    except_id: str | None,
    before: dict[str, Any] | None,
) -> None:
    rule = booking_of(obj, [f for f in obj.fields if not f.get("hidden")])
    if rule is None:
        return
    start_key, end_key = rule["start_field"], rule["end_field"]
    resource_key, free_key = rule["resource_field"], rule["free_field"]
    keys = [k for k in (start_key, end_key, resource_key, free_key) if k]
    # zmiana innych pól (np. notatki) nie sprawdza terminu od nowa
    if before is not None and all(before.get(k) == data.get(k) for k in keys):
        return
    free = {v.lower() for v in rule["free_values"]}
    if free_key and str(data.get(free_key)).lower() in free:
        return
    start = str(data.get(start_key) or "")
    if not start:
        return
    end = str(data.get(end_key) or "") if end_key else ""
    with_time = timed(obj, start_key)
    if end and (end < start or (with_time and end == start)):
        raise _fail("objects.booking_order", "Koniec musi być później niż początek.", end_key)
    await s.execute(
        update(ObjectDef)
        .where(ObjectDef.id == obj.id)
        .values(updated_at=ObjectDef.updated_at)
        .execution_options(synchronize_session=False)
    )
    items = overlap(start_key, end_key, start, end, timed=with_time)
    if resource_key:
        resource = data.get(resource_key)
        if resource in (None, ""):
            label = next(f["label"] for f in obj.fields if f["key"] == resource_key)
            raise _fail("objects.booking_resource", f"Wybierz: {label}.", resource_key)
        items.append(Condition(field=resource_key, op="eq", value=resource))
    if free_key:
        items += [Condition(field=free_key, op="ne", value=v) for v in rule["free_values"]]
    found, _ = await records.query_records(
        s, obj, filters=FilterGroup.model_construct(op="and", items=items), limit=2
    )
    if any(r.id != except_id for r in found):
        raise _fail("objects.booking_taken", "Ten termin jest już zajęty. Wybierz inny.", start_key)
