# SPDX-License-Identifier: LicenseRef-ABPM
"""Komponent „Formularz”: nowy rekord albo edycja rekordu obiektu ze strony.

Dostęp jak do strony (udostępnienie). Formularz obejmuje tylko pola z konfiguracji komponentu (układ albo wybrane pola,
domyślnie wszystkie poza poufnymi), edytować można tylko rekord spełniający filtr komponentu (i wskazany filtrem
strony, gdy komponent go używa). Zapis przechodzi tę samą walidację i audyt co w module obiektów.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import listing
from app.core.errors import DomainError, Issue, NotFound, ValidationFailed
from app.core.filter_expr import Condition, FilterGroup
from modules import objects
from modules.pages.data import Params, _filters, laid_out, pinned_record
from modules.pages.spec import RECORD_PARAM, SLOT_PARAMS, Component, PageSpec


def component(spec: PageSpec, component_id: str) -> Component:
    c = next((x for x in spec.components if x.id == component_id), None)
    if c is None or c.type != "form":
        raise NotFound("komponent", component_id)
    return c


async def _object(s: AsyncSession, c: Component) -> Any:
    try:
        return await objects.get_live(s, c.object_id or "")
    except NotFound:
        raise DomainError(
            "pages.object_missing",
            "Obiekt tego komponentu został usunięty. Zmień konfigurację strony.",
        ) from None


def form_layout(
    obj: Any, c: Component, *, creating: bool, data: dict[str, Any] | None = None
) -> tuple[list[str], list[dict[str, Any]]]:
    """Pola formularza i sekcje. Przy tworzeniu dochodzą wymagane pola spoza układu (bez nich rekord nie powstanie)."""
    fields = objects.to_dict(obj)["fields"]
    if c.sections:
        known = {f["key"] for f in fields}
        sections: list[dict[str, Any]] = [
            {
                **sec.model_dump(exclude={"fields"}),
                "keys": [f.key for f in sec.fields if f.key in known],
            }
            for sec in c.sections
        ]
        keys = [k for sec in sections for k in sec["keys"]]
    else:
        secret = objects.records.confidential_keys(obj)
        keys, sections = laid_out(
            obj, c.layout, c.columns, [f["key"] for f in fields if f["key"] not in secret], data
        )
    if creating:
        missing = [f["key"] for f in fields if f.get("required") and f["key"] not in keys]
        if missing:
            keys = [*keys, *missing]
            sections = [*sections, {"title": "", "columns": 2, "keys": missing}]
    return keys, sections


def _shown(
    obj: Any, c: Component, keys: list[str], sections: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Pola z własnymi tekstami i sekcje o różnych tytułach: przeglądarka przypisuje pole do sekcji po tytule,
    więc powtórzony tytuł (także pusty) dostaje niewidoczne dopełnienie."""
    by_key = {f["key"]: f for f in objects.to_dict(obj)["fields"]}
    own = {f.key: f for sec in c.sections for f in sec.fields}
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    title_of: dict[str, str] = {}
    for sec in sections:
        title = sec["title"]
        while title in seen:
            title += "\u200b"
        seen.add(title)
        title_of.update({k: title for k in sec["keys"]})
        out.append({**{k: v for k, v in sec.items() if k != "keys"}, "title": title})
    fields = []
    for k in keys:
        item = own.get(k)
        fields.append(
            {
                **by_key[k],
                "section": title_of.get(k, ""),
                **({"label": item.label, "own_label": True} if item and item.label else {}),
                **({"help": item.help} if item and item.help else {}),
            }
        )
    return fields, out


def fixed_values(obj: Any, c: Component, params: Params) -> dict[str, Any]:
    """Wartości pól przekazane ze strony (``prefill``): tylko te, dla których parametr ma wartość. Termin z godziną
    dla pola z samą datą zostaje datą."""
    fields = {f["key"]: f for f in objects.to_dict(obj)["fields"]}
    out: dict[str, Any] = {}
    for p in c.prefill:
        value = next(iter(listing.picked(params.get(p.param))), "")
        field = fields.get(p.field)
        if not value or field is None or field["type"] == "file":
            continue
        if field["type"] == "date" and field.get("date_format", "date") == "date":
            value = value[:10]
        out[p.field] = [value] if field["type"] == "multi" else value
    return out


def slot_missing(c: Component, params: Params) -> bool:
    """Formularz rezerwacji bez wybranego terminu nie ma czego zapisać."""
    return any(p.param in SLOT_PARAMS and not params.get(p.param) for p in c.prefill)


async def _fixed_view(s: AsyncSession, obj: Any, values: dict[str, Any]) -> list[dict[str, Any]]:
    """Przekazane wartości do pokazania: nazwa rekordu i etykieta opcji zamiast identyfikatorów."""
    if not values:
        return []
    fields = {f["key"]: f for f in objects.to_dict(obj)["fields"]}
    refs = await objects.records.labels_for(
        s, obj, [objects.ObjectRecord(object_id=obj.id, data=values)]
    )
    out = []
    for key, value in values.items():
        field = fields[key]
        names = {o["key"]: o["label"] for o in field.get("options", [])}
        items = value if isinstance(value, list) else [value]
        shown = ", ".join(str(refs.get(key, {}).get(v, names.get(v, v))) for v in items)
        if field["type"] == "date":
            shown = shown.replace("T", " ")
        out.append({"key": key, "label": field["label"], "value": shown})
    return out


def _title(row: Any, key: str | None) -> str:
    return str((key and row.data.get(key)) or row.id)


async def ref_search(
    s: AsyncSession,
    spec: PageSpec,
    component_id: str,
    params: Params,
    field_key: str,
    *,
    record_id: str,
    q: str,
    ids: list[str],
    limit: int,
    offset: int,
) -> dict[str, Any]:
    """Pole „Odwołanie”: strona rekordów obiektu docelowego do wyboru. Tylko dla pola, które jest w formularzu."""
    c = component(spec, component_id)
    obj = await _object(s, c)
    editing = c.form_mode == "edit"
    if editing and c.param:
        record_id = await _pinned(s, obj, c, params) or ""
    rec = await _editable(s, obj, c, params, record_id) if editing and record_id else None
    keys, _ = form_layout(obj, c, creating=not editing, data=rec.data if rec else None)
    field = next((f for f in objects.to_dict(obj)["fields"] if f["key"] == field_key), None)
    if field is None or field_key not in keys or field["type"] != "reference":
        raise NotFound("pole", field_key)
    try:
        target = await objects.get_live(s, field.get("ref_object") or "")
    except (NotFound, DomainError):
        return {"items": [], "total": 0}
    key = objects.records.title_key(target)
    if ids:
        rows = []
        for rid in ids[:limit]:
            try:
                rows.append(await objects.records.get_record(s, target, rid))
            except NotFound:
                continue
        total = len(rows)
    else:
        needle = q.strip()
        tree = FilterGroup()
        if needle and key:
            tree = FilterGroup.model_construct(
                op="and", items=[Condition(field=key, op="contains", value=needle)]
            )
        rows, total = await objects.records.query_records(
            s, target, filters=tree, sort=key, limit=limit, offset=offset
        )
    return {"items": [{"id": r.id, "name": _title(r, key)} for r in rows], "total": total}


async def _pinned(s: AsyncSession, obj: Any, c: Component, params: Params) -> str | None:
    """Rekord wskazany filtrem strony (``param`` i ``key_field``). ``None`` = filtr niewybrany albo brak rekordu."""
    value = next(iter(listing.picked(params.get(c.param))), "")
    if value == "":
        return None
    rec = await pinned_record(s, obj, c, value)
    return None if rec is None else str(rec.id)


async def _editable(s: AsyncSession, obj: Any, c: Component, params: Params, record_id: str) -> Any:
    """Rekord do edycji: spełnia filtr komponentu i (gdy komponent go używa) jest wskazany filtrem strony."""
    rec = await objects.records.get_record(s, obj, record_id)
    if not objects.records.matches(_filters(c.filters, params), rec.data):
        raise NotFound("rekord", record_id)
    if c.param and record_id != await _pinned(s, obj, c, params):
        raise NotFound("rekord", record_id)
    return rec


async def view(
    s: AsyncSession,
    spec: PageSpec,
    component_id: str,
    params: Params,
    record_id: str,
    *,
    actor_id: str,
) -> dict[str, Any]:
    """Definicja formularza (pola w układzie, opcje odwołań) i, przy edycji, wartości rekordu."""
    c = component(spec, component_id)
    obj = await _object(s, c)
    editing = c.form_mode == "edit"
    if editing and c.param:
        record_id = await _pinned(s, obj, c, params) or ""
        if record_id and c.param == RECORD_PARAM:
            found = await objects.records.get_record(s, obj, record_id)
            if not objects.records.matches(_filters(c.filters, params), found.data):
                record_id = ""
        if not record_id:
            missing = params.get(c.param, "") != ""
            return {"object": obj.name, "mode": c.form_mode, "empty": True, "missing": missing}
    # układ z warunkiem zależy od wartości rekordu, więc rekord czytamy przed układem
    rec = await _editable(s, obj, c, params, record_id) if editing and record_id else None
    if not editing and slot_missing(c, params):
        return {"object": obj.name, "mode": c.form_mode, "empty": True, "need": "slot"}
    keys, sections = form_layout(obj, c, creating=not editing, data=rec.data if rec else None)
    fixed = fixed_values(obj, c, params) if not editing else {}
    keys = [k for k in keys if k not in fixed]
    sections = [{**sec, "keys": [k for k in sec["keys"] if k not in fixed]} for sec in sections]
    fields, shown = _shown(obj, c, keys, sections)
    out: dict[str, Any] = {
        "object": obj.name,
        "mode": c.form_mode,
        "pick": editing and not c.param,
        "fields": fields,
        "sections": shown,
        "record_id": None,
        "values": {},
        "fixed": await _fixed_view(s, obj, fixed),
    }
    if rec is not None:
        objects.records.audit_read(s, obj, [rec.id], actor_id=actor_id, via="page")
        refs = await objects.records.labels_for(s, obj, [rec])
        key = objects.records.title_key(obj)
        out["record_id"] = rec.id
        out["title"] = str((key and rec.data.get(key)) or rec.id)
        out["values"] = {k: rec.data.get(k) for k in keys if k in rec.data}
        out["ref_labels"] = refs
    return out


async def pick(
    s: AsyncSession,
    spec: PageSpec,
    component_id: str,
    params: Params,
    q: str,
    limit: int,
    offset: int,
) -> dict[str, Any]:
    """Rekordy do wyboru w oknie (tryb edycji bez filtra strony): spełniające filtr komponentu, szukanie po nazwie."""
    c = component(spec, component_id)
    obj = await _object(s, c)
    key = objects.records.title_key(obj)
    tree = _filters(c.filters, params)
    needle = q.strip()
    if needle and key:
        own = tree.items if tree.op == "and" else [tree] if tree.items else []
        # bez walidacji: dopisane szukanie nie może przekroczyć limitów filtra z konfiguracji
        tree = FilterGroup.model_construct(
            op="and", items=[*own, Condition(field=key, op="contains", value=needle)]
        )
    rows, total = await objects.records.query_records(
        s, obj, filters=tree, sort=key, limit=limit, offset=offset
    )
    items = [{"id": r.id, "name": str((key and r.data.get(key)) or r.id)} for r in rows]
    return {"items": items, "total": total}


async def save(
    s: AsyncSession,
    spec: PageSpec,
    component_id: str,
    params: Params,
    record_id: str | None,
    data: dict[str, Any],
    *,
    actor_id: str,
) -> dict[str, Any]:
    """Zapis z formularza: tylko pola formularza, walidacja i audyt jak w module obiektów."""
    c = component(spec, component_id)
    obj = await _object(s, c)
    creating = record_id is None
    if creating != (c.form_mode == "create"):
        raise DomainError(
            "pages.form_mode",
            "Ten formularz nie pozwala na taki zapis. Odśwież stronę.",
            status_code=409,
        )
    current = None if record_id is None else await _editable(s, obj, c, params, record_id)
    keys, _ = form_layout(obj, c, creating=creating, data=current.data if current else None)
    if creating:
        if slot_missing(c, params):
            raise DomainError("pages.no_slot", "Najpierw wybierz termin w kalendarzu.")
        fixed = fixed_values(obj, c, params)
        data = {**data, **fixed}
        keys = [*keys, *(k for k in fixed if k not in keys)]
    unknown = sorted(set(data) - set(keys))
    if unknown:
        raise ValidationFailed(
            "Popraw dane rekordu.",
            [
                Issue("pages.form_field", f"Pole „{k}” nie należy do formularza.", f"data.{k}")
                for k in unknown
            ],
        )
    if record_id is None:
        rec = await objects.records.create_record(s, obj, data, created_by=actor_id)
    else:
        rec = await objects.records.update_record(s, obj, record_id, data, actor_id=actor_id)
    return {"id": rec.id}
