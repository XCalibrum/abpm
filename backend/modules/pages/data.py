# SPDX-License-Identifier: LicenseRef-ABPM
"""Dane komponentów strony liczone po stronie serwera: filtry, agregacje (liczba, suma, średnia, min, max), rekord 360.

Komponent dostaje tylko pola, które sam wskazuje w konfiguracji, więc dostęp do strony nie otwiera reszty obiektu.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import filter_expr, listing
from app.core.errors import DomainError, NotFound
from app.core.filter_expr import Condition, FilterGroup
from modules import objects
from modules.pages.spec import (
    MAX_GROUPS,
    MAX_SERIES,
    PARAM_PREFIX,
    RECORD_PARAM,
    BoxField,
    Component,
    PageSpec,
)

Params = dict[str, str]
SCAN = 100_000


def _filters(tree: FilterGroup, params: Params) -> FilterGroup:
    """Filtr komponentu; warunek z ``param:<nazwa>`` bez wartości jest pomijany (filtr strony niewybrany)."""

    def bind(c: Condition) -> Condition | FilterGroup | None:
        value = c.value
        if isinstance(value, str) and value.startswith(PARAM_PREFIX):
            chosen = listing.picked(params.get(value[len(PARAM_PREFIX) :], ""))
            if not chosen:
                return None
            if len(chosen) > 1:  # kilka wartości filtra strony: „dowolna z”, przy „różne” żadna z
                return FilterGroup.model_construct(
                    op="and" if c.op == "ne" else "or",
                    items=[Condition(field=c.field, op=c.op, value=v) for v in chosen],
                )
            value = chosen[0]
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


def laid_out(
    obj: Any,
    layout: str,
    chosen: list[str],
    fallback: list[str],
    data: dict[str, Any] | None = None,
) -> tuple[list[str], list[dict[str, Any]]]:
    """Pola i sekcje widoku rekordu komponentu. Wskazany układ (albo, gdy nic nie wybrano, układ obiektu pasujący
    warunkiem do ``data`` rekordu lub domyślny) daje pola, kolejność i sekcje. Inaczej pola z ``chosen`` (puste = ``fallback``) w sekcjach z definicji obiektu."""
    known = _labels(obj)
    named = objects.layout_sections(obj, layout, data) if layout or not chosen else None
    if named is not None:
        sections = [{**sec, "keys": [k for k in sec["keys"] if k in known]} for sec in named]
        sections = [sec for sec in sections if sec["keys"]]
        return [k for sec in sections for k in sec["keys"]], sections
    keys = [k for k in (chosen or fallback) if k in known]
    return keys, record_sections(obj, keys)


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


EMPTY = "—"
#: etykieta grupy i serii zbierającej resztę (UI pokazuje ją jako „Inne”)
OTHER = "__other__"


def _unit(c: Component) -> str:
    return c.date_unit if c.date_unit != "none" else ("month" if c.by_month else "none")


def _bucket(value: Any, unit: str) -> str:
    if value is None or value == "":
        return EMPTY
    if isinstance(value, bool):
        return "tak" if value else "nie"
    text = str(value)
    if unit == "none":
        return text
    try:
        d = date.fromisoformat(text[:10])
    except ValueError:
        return text[:7] if unit == "month" else text
    if unit == "day":
        return d.isoformat()
    if unit == "week":
        year, week, _ = d.isocalendar()
        return f"{year}-W{week:02d}"
    if unit == "quarter":
        return f"{d.year}-Q{(d.month - 1) // 3 + 1}"
    if unit == "year":
        return str(d.year)
    return d.isoformat()[:7]


def _buckets(raw: Any, unit: str) -> set[str]:
    """Grupy wartości: pole wielokrotnego wyboru liczy rekord w każdej z wybranych grup."""
    if isinstance(raw, list) and raw:
        return {_bucket(v, unit) for v in raw}
    return {_bucket(raw, unit)}


def _ordered(c: Component, points: list[dict[str, Any]], unit: str) -> None:
    order = c.order
    if order == "auto":
        order = "label_asc" if c.chart in ("line", "area") or unit != "none" else "value_desc"
    if order.startswith("label"):
        points.sort(key=lambda p: str(p["label"]), reverse=order == "label_desc")
    else:
        points.sort(key=lambda p: float(p["value"]), reverse=order == "value_desc")


def _running(values: list[float | int]) -> list[float | int]:
    out: list[float | int] = []
    total: float | int = 0
    for v in values:
        total += v
        out.append(round(total, 2) if isinstance(total, float) else total)
    return out


async def _chart(s: AsyncSession, c: Component, params: Params) -> dict[str, Any]:
    """Wykres: grupy (oś X), opcjonalnie serie z drugiego pola, kolejność, „top N” z grupą „Inne” i suma narastająca."""
    obj, rows = await _all(s, c, params)
    unit = _unit(c)
    with_series = bool(c.series_by) and c.chart not in ("pie", "donut")
    vals: dict[str, list[Any]] = defaultdict(list)
    cells: dict[tuple[str, str], list[Any]] = defaultdict(list)
    per_series: dict[str, list[Any]] = defaultdict(list)
    for r in rows:
        xs = _buckets(_label_of(obj, c.group_by, r.data.get(c.group_by)), unit)
        ss = (
            _buckets(_label_of(obj, c.series_by, r.data.get(c.series_by)), "none")
            if with_series
            else {""}
        )
        if c.skip_empty:
            xs.discard(EMPTY)
            ss.discard(EMPTY)
        if not xs or not ss:
            continue
        v = r.data.get(c.field)
        for x in xs:
            vals[x].append(v)
            for sname in ss:
                cells[(x, sname)].append(v)
        for sname in ss:
            per_series[sname].append(v)

    def measure(values: list[Any]) -> float | int:
        return _measure(c.metric, values, len(values)) or 0

    points: list[dict[str, Any]] = [{"label": k, "value": measure(v)} for k, v in vals.items()]
    _ordered(c, points, unit)
    members = {str(p["label"]): [str(p["label"])] for p in points}
    if c.top and len(points) > c.top:
        rest = [str(p["label"]) for p in points[c.top :]]
        points = points[: c.top]
        if c.others:
            points.append({"label": OTHER, "value": measure([v for k in rest for v in vals[k]])})
            members[OTHER] = rest
    truncated = len(points) > MAX_GROUPS
    points = points[:MAX_GROUPS]

    series: list[dict[str, Any]] = []
    if with_series:
        names = sorted(per_series)
        groups = {n: [n] for n in names}
        if len(names) > MAX_SERIES:
            big = sorted(names, key=lambda n: -float(measure(per_series[n])))[: MAX_SERIES - 1]
            kept = sorted(big)
            groups = {n: [n] for n in kept}
            groups[OTHER] = [n for n in names if n not in big]
        for name, parts in groups.items():
            values = [
                measure(
                    [v for x in members[str(p["label"])] for sn in parts for v in cells[(x, sn)]]
                )
                for p in points
            ]
            series.append({"label": name, "values": _running(values) if c.cumulative else values})
    if c.cumulative:
        for p, v in zip(points, _running([p["value"] for p in points]), strict=True):
            p["value"] = v
    return {"kind": c.chart, "points": points, "series": series, "truncated": truncated}


async def filter_options(
    s: AsyncSession, c: Component, filters: FilterGroup | None = None
) -> dict[str, Any]:
    obj = await _object(s, c.object_id)
    rows, _ = await objects.records.query_records(s, obj, filters=filters, limit=SCAN)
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


async def pinned_record(s: AsyncSession, obj: Any, c: Component, value: str) -> Any:
    """Rekord wskazany parametrem strony: id z linku (``_record``, także musi spełniać filtr komponentu) albo
    pierwszy z polem klucza równym wartości. ``None`` = nie ma takiego."""
    if c.param == RECORD_PARAM:
        try:
            rec = await objects.records.get_record(s, obj, value)
        except NotFound:
            return None
        return rec
    rows, _ = await objects.records.query_records(
        s, obj, filters=[objects.Filter(field=c.key_field, op="eq", value=value)], limit=1
    )
    return rows[0] if rows else None


async def _record(s: AsyncSession, c: Component, params: Params) -> dict[str, Any]:
    value = next(iter(listing.picked(params.get(c.param))), "")
    if value == "":
        return {"empty": True}
    obj = await _object(s, c.object_id)
    rec = await pinned_record(s, obj, c, value)
    if rec is None or (
        c.param == RECORD_PARAM
        and not objects.records.matches(_filters(c.filters, params), rec.data)
    ):
        return {"empty": True, "missing": True}
    keys, sections = laid_out(obj, c.layout, c.columns, list(_labels(obj)), rec.data)
    columns = _cols(obj, keys)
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
        "sections": sections,
        "related": related,
    }


def moment(value: Any) -> datetime | None:
    """Data albo data z godziną z pola rekordu (ISO), bez strefy: strefa jest zamieniana na UTC."""
    if value is None or value == "" or isinstance(value, bool):
        return None
    text = str(value).strip().replace("Z", "+00:00")
    try:
        out = datetime.fromisoformat(text) if len(text) > 10 else None
        if out is None:
            d = date.fromisoformat(text)
            out = datetime(d.year, d.month, d.day)
    except ValueError:
        return None
    if out.tzinfo is not None:
        out = out.astimezone(UTC).replace(tzinfo=None)
    return out


Window = tuple[datetime | None, datetime | None]


def _box_columns(obj: Any, c: Component) -> list[dict[str, Any]]:
    fields = _labels(obj)
    chosen = c.box or [BoxField(key=k) for k in list(fields)[:1]]
    return [
        {
            "key": b.key,
            "label": b.label or fields[b.key]["label"],
            "type": fields[b.key]["type"],
            "show_label": b.show_label,
        }
        for b in chosen
        if b.key in fields
    ]


async def _timeline(
    s: AsyncSession, c: Component, params: Params, window: Window
) -> dict[str, Any]:
    """Oś czasu: rekordy z datą początku (i końca) w oknie widoku, posortowane po początku, najwyżej ``limit``."""
    obj, rows = await _all(s, c, params)
    lo, hi = window
    items: list[tuple[datetime, Any, datetime | None]] = []
    for r in rows:
        start = moment(r.data.get(c.start_field))
        if start is None:
            continue
        end = moment(r.data.get(c.end_field)) if c.end_field else None
        if end is not None and end < start:
            end = None
        if hi is not None and start > hi:
            continue
        if lo is not None and (end or start) < lo:
            continue
        items.append((start, r, end))
    items.sort(key=lambda x: (x[0], x[1].id))
    columns = _box_columns(obj, c)
    labels = await objects.records.labels_for(s, obj, [r for _, r, _ in items[: c.limit]])

    def value(r: Any, key: str) -> Any:
        raw = r.data.get(key)
        names = labels.get(key)
        if names is not None and raw not in (None, ""):
            return names.get(str(raw), raw)
        return _label_of(obj, key, raw)

    out = []
    for _, r, end in items[: c.limit]:
        color = value(r, c.color_field) if c.color_field else None
        out.append(
            {
                "id": r.id,
                "start": str(r.data.get(c.start_field)),
                "end": str(r.data.get(c.end_field)) if end is not None else None,
                "color": None if color in (None, "") else str(color),
                "values": {col["key"]: value(r, col["key"]) for col in columns},
            }
        )
    return {
        "columns": columns,
        "items": out,
        "total": len(items),
        "truncated": len(items) > c.limit,
    }


async def record_detail(
    s: AsyncSession,
    spec: PageSpec,
    component_id: str,
    record_id: str,
    params: Params,
    *,
    actor_id: str,
) -> dict[str, Any]:
    """Pełny rekord do podglądu (tylko odczyt) z komponentu osi czasu: rekord musi spełniać filtr komponentu,
    pola z ``detail_columns`` (puste = wszystkie poza poufnymi) w układzie sekcji obiektu."""
    c = next((x for x in spec.components if x.id == component_id), None)
    if c is None or c.type != "timeline":
        raise NotFound("komponent", component_id)
    try:
        obj = await _object(s, c.object_id)
    except NotFound:
        raise DomainError(
            "pages.object_missing",
            "Obiekt tego komponentu został usunięty. Zmień konfigurację strony.",
        ) from None
    rec = await objects.records.get_record(s, obj, record_id)
    if not objects.records.matches(_filters(c.filters, params), rec.data):
        raise NotFound("rekord", record_id)
    objects.records.audit_read(s, obj, [rec.id], actor_id=actor_id, via="page")
    secret = objects.records.confidential_keys(obj)
    keys, sections = laid_out(
        obj, c.layout, c.detail_columns, [k for k in _labels(obj) if k not in secret], rec.data
    )
    columns = _cols(obj, keys)
    labels = await objects.records.labels_for(s, obj, [rec])

    def value(key: str) -> Any:
        raw = rec.data.get(key)
        names = labels.get(key)
        if names is not None and raw not in (None, ""):
            return names.get(str(raw), raw)
        if isinstance(raw, dict) and "content_type" in raw:
            return raw.get("name", "")
        return _label_of(obj, key, raw)

    box = _box_columns(obj, c)
    title = value(box[0]["key"]) if box else None
    return {
        "id": rec.id,
        "object": obj.name,
        "title": "" if title in (None, "") else str(title),
        "fields": [{**col, "value": value(col["key"])} for col in columns],
        "sections": sections,
    }


async def component_data(
    s: AsyncSession,
    spec: PageSpec,
    component_id: str,
    params: Params,
    offset: int = 0,
    window: Window = (None, None),
    column: str | None = None,
) -> dict[str, Any]:
    from modules.pages import apps  # lokalnie: ``apps`` korzysta z funkcji tego modułu

    c = next((x for x in spec.components if x.id == component_id), None)
    if c is None:
        raise NotFound("komponent", component_id)
    try:
        if c.type == "timeline":
            return await _timeline(s, c, params, window)
        if c.type == "table":
            return await _table(s, c, params, offset)
        if c.type == "kpi":
            return await _kpi(s, c, params)
        if c.type == "chart":
            return await _chart(s, c, params)
        if c.type == "filter":
            return await filter_options(s, c)
        if c.type == "record":
            return await _record(s, c, params)
        if c.type == "gallery":
            return await apps.gallery(s, c, params, offset, column)
        if c.type == "kanban":
            return await apps.kanban(s, c, params, offset, column)
        if c.type == "calendar":
            return await apps.calendar(s, c, params, window)
    except NotFound:
        raise DomainError(
            "pages.object_missing",
            "Obiekt tego komponentu został usunięty. Zmień konfigurację strony.",
        ) from None
    return {}
