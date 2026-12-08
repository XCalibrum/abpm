# SPDX-License-Identifier: LicenseRef-ABPM
"""Dane komponentów strony liczone po stronie serwera: filtry, agregacje (liczba, suma, średnia, min, max), rekord 360.

Komponent dostaje tylko pola, które sam wskazuje w konfiguracji, więc dostęp do strony nie otwiera reszty obiektu.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import filter_expr
from app.core.errors import DomainError, NotFound
from app.core.filter_expr import Condition, FilterGroup
from modules import objects
from modules.pages.spec import MAX_GROUPS, PARAM_PREFIX, Component, PageSpec

Params = dict[str, str]
SCAN = 100_000


def _filters(tree: FilterGroup, params: Params) -> FilterGroup:
    """Filtr komponentu; warunek z ``param:<nazwa>`` bez wartości jest pomijany (filtr strony niewybrany)."""

    def bind(c: Condition) -> Condition | None:
        value = c.value
        if isinstance(value, str) and value.startswith(PARAM_PREFIX):
            value = params.get(value[len(PARAM_PREFIX) :], "")
            if value == "":
                return None
        return Condition(field=c.field, op=c.op, value=value)

    return filter_expr.map_conditions(tree, bind)


async def _object(s: AsyncSession, object_id: str | None) -> Any:
    if not object_id:
        raise DomainError("pages.bad_component", "Komponent nie ma obiektu.")
    return await objects.get_live(s, object_id)


def record_sections(obj: Any, keys: list[str]) -> list[dict[str, Any]]:
    """Układ karty rekordu jak w formularzu obiektu: sekcje z definicji (kolejność, kolumny), w nich pokazane pola
    w kolejności definicji. Sekcje bez pokazanych pól odpadają."""
    shown = set(keys)
    fields = [f for f in obj.fields if f["key"] in shown and not f.get("hidden")]
    out: list[dict[str, Any]] = []
    for sec in obj.sections or []:
        if not any(x["title"] == sec.get("title", "") for x in out):
            out.append(
                {"title": sec.get("title", ""), "columns": sec.get("columns", 2), "keys": []}
            )
    for f in fields:
        title = f.get("section") or ""
        sec = next((x for x in out if x["title"] == title), None)
        if sec is None:
            sec = {"title": title, "columns": 2, "keys": []}
            out.append(sec)
        sec["keys"].append(f["key"])
    named = [x for x in out if x["keys"]]
    if not obj.sections:
        named.sort(
            key=lambda x: x["title"] == ""
        )  # bez zapisanego układu: pola bez sekcji na końcu
    return named


def _labels(obj: Any) -> dict[str, dict[str, Any]]:
    return {f["key"]: f for f in objects.to_dict(obj)["fields"]}


def _cols(obj: Any, keys: list[str]) -> list[dict[str, str]]:
    fields = _labels(obj)
    chosen = keys or list(fields)
    return [
        {"key": k, "label": fields[k]["label"], "type": fields[k]["type"]}
        for k in chosen
        if k in fields
    ]


def _label_of(obj: Any, key: str, value: Any) -> Any:
    """Wartość do pokazania: dla pól wyboru etykieta opcji zamiast zapisanego klucza."""
    field = _labels(obj).get(key)
    if field is None or field["type"] not in ("choice", "multi") or value in (None, ""):
        return value
    names = {o["key"]: o["label"] for o in field.get("options", [])}
    if isinstance(value, list):
        return [names.get(v, v) for v in value]
    return names.get(value, value)


def _number(v: Any) -> float | None:
    return float(v) if isinstance(v, int | float) and not isinstance(v, bool) else None


def _measure(metric: str, values: list[Any], count: int) -> float | int | None:
    if metric == "count":
        return count
    nums = [n for v in values if (n := _number(v)) is not None]
    if not nums:
        return None
    result = {"sum": sum(nums), "avg": sum(nums) / len(nums), "min": min(nums), "max": max(nums)}[
        metric
    ]
    return int(result) if result == int(result) else round(result, 2)


async def _table(s: AsyncSession, c: Component, params: Params, offset: int = 0) -> dict[str, Any]:
    obj = await _object(s, c.object_id)
    rows, total = await objects.records.query_records(
        s,
        obj,
        filters=_filters(c.filters, params),
        sort=c.sort or None,
        desc=c.desc,
        limit=c.limit,
        offset=max(0, offset) if c.paginate else 0,
    )
    columns = _cols(obj, c.columns)
    keys = [col["key"] for col in columns]
    return {
        "columns": columns,
        "rows": [{"id": r.id, **{k: _label_of(obj, k, r.data.get(k)) for k in keys}} for r in rows],
        "total": total,
        "offset": max(0, offset) if c.paginate else 0,
    }


async def _all(s: AsyncSession, c: Component, params: Params) -> tuple[Any, list[Any]]:
    obj = await _object(s, c.object_id)
    rows, _ = await objects.records.query_records(
        s, obj, filters=_filters(c.filters, params), limit=SCAN
    )
    return obj, rows


async def _kpi(s: AsyncSession, c: Component, params: Params) -> dict[str, Any]:
    _, rows = await _all(s, c, params)
    value = _measure(c.metric, [r.data.get(c.field) for r in rows], len(rows))
    return {"value": value, "metric": c.metric, "count": len(rows)}


def _bucket(value: Any, by_month: bool) -> str:
    if value is None or value == "":
        return "—"
    if isinstance(value, bool):
        return "tak" if value else "nie"
    text = str(value)
    return text[:7] if by_month else text


async def _chart(s: AsyncSession, c: Component, params: Params) -> dict[str, Any]:
    obj, rows = await _all(s, c, params)
    groups: dict[str, list[Any]] = defaultdict(list)
    counts: dict[str, int] = defaultdict(int)
    for r in rows:
        raw = _label_of(obj, c.group_by, r.data.get(c.group_by))
        # pole wielokrotnego wyboru liczy rekord w każdej z wybranych grup
        for key in (
            {_bucket(v, c.by_month) for v in raw}
            if isinstance(raw, list) and raw
            else {_bucket(raw, c.by_month)}
        ):
            groups[key].append(r.data.get(c.field))
            counts[key] += 1
    points = [{"label": k, "value": _measure(c.metric, groups[k], counts[k]) or 0} for k in groups]
    points.sort(key=lambda p: p["label"] if c.chart == "line" else -float(p["value"]))
    return {"kind": c.chart, "points": points[:MAX_GROUPS], "truncated": len(points) > MAX_GROUPS}


async def _filter(s: AsyncSession, c: Component) -> dict[str, Any]:
    obj = await _object(s, c.object_id)
    rows, _ = await objects.records.query_records(s, obj, limit=SCAN)
    # wartości do wyboru z pola filtra i z kolejnych pól (``columns``), każda wartość raz
    keys = list(dict.fromkeys([c.field, *c.columns]))
    seen: dict[str, str] = {}
    for r in rows:
        for key in keys:
            v = r.data.get(key)
            for item in v if isinstance(v, list) else [v]:
                if item not in (None, ""):
                    seen.setdefault(str(item), key)
    options = sorted(seen)[:200]
    # etykiety opcji wyboru do pokazania obok zapisanych kluczy (filtr strony porównuje klucze)
    labels = {o: str(_label_of(obj, seen[o], o)) for o in options}
    return {
        "param": c.param,
        "options": options,
        "labels": {k: v for k, v in labels.items() if k != v},
    }


async def _record(s: AsyncSession, c: Component, params: Params) -> dict[str, Any]:
    value = params.get(c.param, "")
    if value == "":
        return {"empty": True}
    obj = await _object(s, c.object_id)
    rows, _ = await objects.records.query_records(
        s, obj, filters=[objects.Filter(field=c.key_field, op="eq", value=value)], limit=1
    )
    if not rows:
        return {"empty": True, "missing": True}
    rec = rows[0]
    columns = _cols(obj, c.columns)
    related = []
    for rel in c.related:
        rel_obj = await objects.get_live(s, rel.object_id)
        source = rec.data.get(rel.source_field)
        rel_rows: list[Any] = []
        total = 0
        if source not in (None, ""):
            rel_rows, total = await objects.records.query_records(
                s,
                rel_obj,
                filters=[objects.Filter(field=rel.match_field, op="eq", value=source)],
                limit=rel.limit,
            )
        rel_cols = _cols(rel_obj, rel.columns)
        related.append(
            {
                "title": rel.title or rel_obj.name,
                "columns": rel_cols,
                "rows": [
                    {
                        "id": r.id,
                        **{
                            col["key"]: _label_of(rel_obj, col["key"], r.data.get(col["key"]))
                            for col in rel_cols
                        },
                        **(
                            {"_run": str(r.data.get(rel.run_field))}
                            if rel.run_field and r.data.get(rel.run_field)
                            else {}
                        ),
                        **(
                            {"_retry": True}
                            if rel.run_field
                            and rel.retry_field
                            and r.data.get(rel.run_field)
                            and str(r.data.get(rel.retry_field)) == rel.retry_value
                            else {}
                        ),
                        **(
                            {"_result": str(r.data.get(rel.result_field))}
                            if rel.result_field and r.data.get(rel.result_field) not in (None, "")
                            else {}
                        ),
                    }
                    for r in rel_rows
                ],
                "total": total,
            }
        )
    return {
        "empty": False,
        "id": rec.id,
        "fields": [
            {**col, "value": _label_of(obj, col["key"], rec.data.get(col["key"]))}
            for col in columns
        ],
        "sections": record_sections(obj, [col["key"] for col in columns]),
        "related": related,
    }


async def component_data(
    s: AsyncSession, spec: PageSpec, component_id: str, params: Params, offset: int = 0
) -> dict[str, Any]:
    c = next((x for x in spec.components if x.id == component_id), None)
    if c is None:
        raise NotFound("komponent", component_id)
    try:
        if c.type == "table":
            return await _table(s, c, params, offset)
        if c.type == "kpi":
            return await _kpi(s, c, params)
        if c.type == "chart":
            return await _chart(s, c, params)
        if c.type == "filter":
            return await _filter(s, c)
        if c.type == "record":
            return await _record(s, c, params)
    except NotFound:
        raise DomainError(
            "pages.object_missing",
            "Obiekt tego komponentu został usunięty. Zmień konfigurację strony.",
        ) from None
    return {}
