# SPDX-License-Identifier: LicenseRef-ABPM
"""Komponenty aplikacyjne: galeria, kalendarz terminów i kanban.

Dane idą stronami (galeria, kanban) albo w oknie czasu (kalendarz), nigdy wszystkie rekordy. Oglądający dostaje
tylko pola wskazane w komponencie, a zapis (przeniesienie karty) przechodzi walidację i audyt modułu obiektów.
"""

from __future__ import annotations

import re
from datetime import timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError, Issue, NotFound, ValidationFailed
from app.core.filter_expr import Condition, FilterGroup, conditions
from modules import files, objects
from modules.pages.data import Params, Window, _filters, _label_of, _labels, _object
from modules.pages.spec import PARAM_PREFIX, Component, PageSpec

#: rzędy galerii: tyle kategorii na raz, reszta po „Pokaż więcej”
ROWS = 8
MAX_COLUMNS = 20
#: kalendarz: najdłuższe okno i najwięcej zajętych terminów w oknie
MAX_WINDOW = timedelta(days=42)
MAX_BUSY = 500
NONE_COLUMN = "__none__"
VIDEO_TYPES = frozenset({"video/mp4", "video/webm", "video/ogg"})
_RANGE = re.compile(r"^bytes=(\d*)-(\d*)$")


def _and(*parts: Condition | FilterGroup) -> FilterGroup:
    """Złożenie warunków bez walidacji: dopisane warunki nie mogą przekroczyć limitów filtra z konfiguracji."""
    items: list[Condition | FilterGroup] = []
    for part in parts:
        if isinstance(part, FilterGroup):
            if part.op == "and":
                items += part.items
            elif part.items:
                items.append(part)
        else:
            items.append(part)
    return FilterGroup.model_construct(op="and", items=items)


def _component(spec: PageSpec, component_id: str, kind: str) -> Component:
    c = next((x for x in spec.components if x.id == component_id), None)
    if c is None or c.type != kind:
        raise NotFound("komponent", component_id)
    return c


def _broken(message: str) -> DomainError:
    return DomainError("pages.bad_component", f"{message} Zmień konfigurację strony.")


async def _cards(s: AsyncSession, obj: Any, c: Component, rows: list[Any]) -> list[dict[str, Any]]:
    """Kafelki rekordów: tytuł, wskazane pola z etykietami i informacja o zdjęciu albo filmie."""
    fields = _labels(obj)
    title = c.title_field or objects.records.title_key(obj)
    refs = await objects.records.labels_for(s, obj, rows)

    def value(r: Any, key: str) -> Any:
        raw = r.data.get(key)
        if raw in (None, ""):
            return ""
        if key in refs:
            return refs[key].get(str(raw), raw)
        if isinstance(raw, dict):
            return raw.get("name", "")
        out = _label_of(obj, key, raw)
        if isinstance(out, list):
            return ", ".join(str(x) for x in out)
        if fields.get(key, {}).get("type") == "date":
            return str(out).replace("T", " ")
        return out

    def media(r: Any) -> dict[str, str] | None:
        raw = r.data.get(c.media_field) if c.media_field in fields else None
        ctype = str(raw.get("content_type", "")) if isinstance(raw, dict) else ""
        if ctype in VIDEO_TYPES:
            return {"type": "video", "file": str(raw["id"])}  # type: ignore[index]
        if ctype in files.INLINE_TYPES and ctype.startswith("image/"):
            return {"type": "image", "file": str(raw["id"])}  # type: ignore[index]
        return None

    return [
        {
            "id": r.id,
            "title": str(value(r, title) if title else "") or "",
            "lines": [
                {"key": k, "label": fields[k]["label"], "value": value(r, k)}
                for k in c.columns
                if k in fields and k != title
            ],
            "media": media(r),
        }
        for r in rows
    ]


async def _page_of(
    s: AsyncSession, obj: Any, c: Component, tree: FilterGroup, offset: int
) -> tuple[list[dict[str, Any]], int]:
    rows, total = await objects.records.query_records(
        s,
        obj,
        filters=tree,
        sort=c.sort or None,
        desc=c.desc,
        limit=c.limit,
        offset=max(0, offset),
    )
    return await _cards(s, obj, c, rows), total


# ------------------------------------------------------------------------------------------------ galeria


async def _categories(
    s: AsyncSession, obj: Any, key: str, offset: int
) -> tuple[list[tuple[str, str]], int]:
    """Kategorie rzędów: opcje pola wyboru albo rekordy obiektu, do którego pole się odwołuje (stronami)."""
    field = _labels(obj).get(key)
    if field is not None and field["type"] == "choice":
        options = [(o["key"], o["label"]) for o in field.get("options", [])]
        return options[offset : offset + ROWS], len(options)
    if field is not None and field["type"] == "reference":
        target = await objects.get_live(s, field.get("ref_object") or "")
        name = objects.records.title_key(target)
        rows, total = await objects.records.query_records(
            s, target, sort=name, limit=ROWS, offset=offset
        )
        return [(r.id, str((name and r.data.get(name)) or r.id)) for r in rows], total
    raise _broken("Pole kategorii nie jest już polem wyboru ani odwołaniem.")


async def gallery(
    s: AsyncSession, c: Component, params: Params, offset: int, column: str | None
) -> dict[str, Any]:
    """Siatka i slajdy: strona kafelków. Rzędy: kategorie stronami, a ``column`` doczytuje jeden rząd."""
    obj = await _object(s, c.object_id)
    tree = _filters(c.filters, params)
    if c.gallery_view != "rows" or not c.group_by:
        items, total = await _page_of(s, obj, c, tree, offset)
        return {"items": items, "total": total, "offset": max(0, offset)}

    async def row(key: str, at: int) -> tuple[list[dict[str, Any]], int]:
        only = _and(tree, Condition(field=c.group_by, op="eq", value=key))
        return await _page_of(s, obj, c, only, at)

    if column is not None:
        items, total = await row(column, offset)
        return {"items": items, "total": total, "offset": max(0, offset)}
    categories, count = await _categories(s, obj, c.group_by, max(0, offset))
    rows = []
    for key, label in categories:
        items, total = await row(key, 0)
        if total:
            rows.append({"key": key, "label": label, "items": items, "total": total})
    return {"rows": rows, "categories": count, "next": max(0, offset) + len(categories)}


async def media(
    s: AsyncSession, spec: PageSpec, component_id: str, params: Params, record_id: str
) -> tuple[Any, bytes]:
    c = _component(spec, component_id, "gallery")
    obj = await _object(s, c.object_id)
    rec = await objects.records.get_record(s, obj, record_id)
    if not objects.records.matches(_filters(c.filters, params), rec.data):
        raise NotFound("rekord", record_id)
    raw = rec.data.get(c.media_field) if c.media_field in _labels(obj) else None
    if not isinstance(raw, dict) or not raw.get("id"):
        raise NotFound("plik", record_id)
    file, content = await files.content(s, str(raw["id"]))
    shown = file.content_type in VIDEO_TYPES or (
        file.content_type in files.INLINE_TYPES and file.content_type.startswith("image/")
    )
    if not shown:
        raise NotFound("plik", record_id)
    return file, content


def byte_range(header: str, size: int) -> tuple[int, int] | None:
    """Jeden zakres ``bytes=a-b``. ``None`` = cały plik (brak albo niezrozumiały nagłówek)."""
    found = _RANGE.match(header.strip())
    if found is None or size == 0:
        return None
    first, last = found.groups()
    if first:
        start, end = int(first), min(int(last), size - 1) if last else size - 1
    elif last:
        start, end = max(0, size - int(last)), size - 1
    else:
        return None
    return (start, end) if start <= end else None


# ------------------------------------------------------------------------------------------------ kanban


def _options(obj: Any, c: Component) -> list[tuple[str, str]]:
    field = _labels(obj).get(c.group_by)
    if field is None or field["type"] != "choice":
        raise _broken("Pole statusu nie jest już polem wyboru.")
    return [(o["key"], o["label"]) for o in field.get("options", [])][:MAX_COLUMNS]


def _column_tree(c: Component, tree: FilterGroup, key: str, keys: list[str]) -> FilterGroup:
    if key == NONE_COLUMN:
        return _and(tree, *(Condition(field=c.group_by, op="ne", value=k) for k in keys))
    return _and(tree, Condition(field=c.group_by, op="eq", value=key))


async def kanban(
    s: AsyncSession, c: Component, params: Params, offset: int, column: str | None
) -> dict[str, Any]:
    """Kolumny z opcji pola statusu, każda z pierwszą stroną kart. ``column`` i ``offset`` doczytują jedną."""
    obj = await _object(s, c.object_id)
    options = _options(obj, c)
    keys = [k for k, _ in options]
    tree = _filters(c.filters, params)
    if column is not None:
        items, total = await _page_of(s, obj, c, _column_tree(c, tree, column, keys), offset)
        return {"items": items, "total": total, "offset": max(0, offset)}
    columns = []
    for key, label in [*options, (NONE_COLUMN, "")]:
        items, total = await _page_of(s, obj, c, _column_tree(c, tree, key, keys), 0)
        if key != NONE_COLUMN or total:
            columns.append({"key": key, "label": label, "items": items, "total": total})
    return {"columns": columns, "movable": c.movable}


async def move(
    s: AsyncSession,
    spec: PageSpec,
    component_id: str,
    params: Params,
    record_id: str,
    to: str,
    *,
    actor_id: str,
) -> dict[str, Any]:
    c = _component(spec, component_id, "kanban")
    if not c.movable:
        raise DomainError("pages.not_movable", "Tej tablicy nie można zmieniać.", status_code=409)
    obj = await _object(s, c.object_id)
    if to not in [k for k, _ in _options(obj, c)]:
        raise ValidationFailed(
            "Popraw przeniesienie.",
            [Issue("pages.bad_column", "Nie ma takiej kolumny.", "to")],
        )
    rec = await objects.records.get_record(s, obj, record_id)
    if not objects.records.matches(_filters(c.filters, params), rec.data):
        raise NotFound("rekord", record_id)
    await objects.records.update_record(s, obj, record_id, {c.group_by: to}, actor_id=actor_id)
    return {"id": record_id, "to": to}


# ------------------------------------------------------------------------------------------------ kalendarz


def _missing_param(c: Component, params: Params) -> str:
    """Parametr filtra bez wartości (np. nie wybrano lekarza): kalendarz nie może wtedy pokazać wolnych terminów."""
    for cond in conditions(c.filters):
        value = cond.value
        if isinstance(value, str) and value.startswith(PARAM_PREFIX):
            name = value[len(PARAM_PREFIX) :]
            if not params.get(name):
                return name
    return ""


async def calendar(s: AsyncSession, c: Component, params: Params, window: Window) -> dict[str, Any]:
    """Zajęte terminy w oknie czasu. Bez wskazanych pól (``box``) oglądający widzi tylko, że termin jest zajęty."""
    obj = await _object(s, c.object_id)
    fields = _labels(obj)
    start = fields.get(c.start_field)
    if start is None or start["type"] != "date":
        raise _broken("Pole początku nie jest już polem daty.")
    timed = start.get("date_format") == "datetime"
    rule = obj.booking or {}
    out: dict[str, Any] = {"timed": timed, "items": [], "columns": [], "truncated": False}
    out["guarded"] = bool(
        rule.get("start_field") == c.start_field and rule.get("end_field", "") == c.end_field
    )
    if need := _missing_param(c, params):
        return {**out, "need": need}
    lo, hi = window
    if lo is None or hi is None or not timedelta(0) < hi - lo <= MAX_WINDOW:
        raise ValidationFailed(
            "Popraw zakres kalendarza.",
            [Issue("pages.bad_window", "Zakres może mieć od 1 do 42 dni.", "window_to")],
        )
    first, after = lo.date().isoformat(), hi.date().isoformat()
    begins = Condition(field=c.start_field, op="gte", value=first)
    reaches: Condition | FilterGroup = begins
    if c.end_field:
        ends = Condition(field=c.end_field, op="gte", value=first)
        reaches = FilterGroup.model_construct(op="or", items=[ends, begins])
    parts: list[Condition | FilterGroup] = [
        _filters(c.filters, params),
        Condition(field=c.start_field, op="lt", value=after),
        reaches,
    ]
    # rekordy, które nie zajmują terminu (np. odwołane), nie są pokazywane jako zajęte
    if rule.get("free_field"):
        parts += [
            Condition(field=rule["free_field"], op="ne", value=v) for v in rule["free_values"]
        ]
    rows, total = await objects.records.query_records(
        s, obj, filters=_and(*parts), sort=c.start_field, limit=MAX_BUSY
    )
    shown = Component.model_validate(
        {**c.model_dump(), "columns": [b.key for b in c.box], "title_field": ""}
    )
    cards = await _cards(s, obj, shown, rows) if c.box else []
    labels = {b.key: b.label for b in c.box if b.label}
    title = objects.records.title_key(obj)
    for i, r in enumerate(rows):
        lines = [
            {**line, "label": labels.get(line["key"], line["label"])}
            for line in (cards[i]["lines"] if cards else [])
        ]
        # pole tytułu rekordu pokazuje się tylko wtedy, gdy jest wśród wskazanych pól
        if title and cards and any(b.key == title for b in c.box):
            lines.insert(
                0, {"key": title, "label": fields[title]["label"], "value": cards[i]["title"]}
            )
        out["items"].append(
            {
                "id": r.id,
                "start": str(r.data.get(c.start_field)),
                "end": str(r.data.get(c.end_field) or "") if c.end_field else "",
                "lines": lines,
            }
        )
    out["truncated"] = total > len(rows)
    return out
