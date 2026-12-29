# SPDX-License-Identifier: LicenseRef-ABPM
"""Komponent „Formularz”: nowy rekord albo edycja rekordu obiektu ze strony.

Dostęp jak do strony (udostępnienie). Formularz obejmuje tylko pola z konfiguracji komponentu (układ albo wybrane pola,
domyślnie wszystkie poza poufnymi), edytować można tylko rekord spełniający filtr komponentu (i wskazany filtrem
strony, gdy komponent go używa). Zapis przechodzi tę samą walidację i audyt co w module obiektów.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError, Issue, NotFound, ValidationFailed
from app.core.filter_expr import Condition, FilterGroup
from modules import objects
from modules.pages.data import Params, _filters, laid_out
from modules.pages.spec import Component, PageSpec

REF_OPTIONS = 200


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


async def _ref_options(
    s: AsyncSession, fields: list[dict[str, Any]]
) -> dict[str, list[dict[str, str]]]:
    """Pola „Odwołanie”: rekordy obiektu docelowego do wyboru (nazwa = pierwsze pole tekstowe)."""
    out: dict[str, list[dict[str, str]]] = {}
    for f in fields:
        if f["type"] != "reference" or not f.get("ref_object"):
            continue
        try:
            target = await objects.get_live(s, f["ref_object"])
        except (NotFound, DomainError):
            out[f["key"]] = []
            continue
        rows, _ = await objects.records.query_records(s, target, limit=REF_OPTIONS)
        key = objects.records.title_key(target)
        out[f["key"]] = [
            {"key": r.id, "label": str((key and r.data.get(key)) or r.id)} for r in rows
        ]
    return out


async def _pinned(s: AsyncSession, obj: Any, c: Component, params: Params) -> str | None:
    """Rekord wskazany filtrem strony (``param`` i ``key_field``). ``None`` = filtr niewybrany albo brak rekordu."""
    value = params.get(c.param, "")
    if value == "":
        return None
    rows, _ = await objects.records.query_records(
        s, obj, filters=[objects.Filter(field=c.key_field, op="eq", value=value)], limit=1
    )
    return rows[0].id if rows else None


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
        if not record_id:
            missing = params.get(c.param, "") != ""
            return {"object": obj.name, "mode": c.form_mode, "empty": True, "missing": missing}
    # układ z warunkiem zależy od wartości rekordu, więc rekord czytamy przed układem
    rec = await _editable(s, obj, c, params, record_id) if editing and record_id else None
    keys, sections = form_layout(obj, c, creating=not editing, data=rec.data if rec else None)
    by_key = {f["key"]: f for f in objects.to_dict(obj)["fields"]}
    title_of = {k: sec["title"] for sec in sections for k in sec["keys"]}
    fields = [{**by_key[k], "section": title_of.get(k, "")} for k in keys]
    out: dict[str, Any] = {
        "object": obj.name,
        "mode": c.form_mode,
        "pick": editing and not c.param,
        "fields": fields,
        "sections": [{"title": sec["title"], "columns": sec["columns"]} for sec in sections],
        "ref_options": await _ref_options(s, fields),
        "record_id": None,
        "values": {},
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
