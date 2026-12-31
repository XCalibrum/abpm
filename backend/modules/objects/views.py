# SPDX-License-Identifier: LicenseRef-ABPM
"""Widoki list rekordów obiektu: kolumny, stały filtr i akcja „Uruchom proces” przy wierszu."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import filter_expr
from app.core.errors import Conflict, Issue, NotFound, ValidationFailed
from app.core.filter_expr import FilterGroup
from modules import audit
from modules.identity import Principal
from modules.objects import access
from modules.objects.models import ObjectDef, ObjectListView
from modules.objects.records import as_tree
from modules.objects.spec import MAX_FIELDS

MAX_VIEWS = 30


class ListViewSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=80)
    columns: list[str] = Field(
        min_length=1,
        max_length=MAX_FIELDS,
        description="Klucze pól opublikowanego obiektu w kolejności kolumn.",
    )
    filters: FilterGroup = Field(
        default_factory=FilterGroup,
        description=(
            'Stały filtr widoku: drzewo {"op": "and"|"or", "items": [{field, op, value} albo grupa]}, '
            "op warunku: eq, ne, gt, gte, lt, lte, contains. Pusty = wszystkie rekordy."
        ),
    )
    run_action: bool = Field(
        default=True, description="Czy przy każdym rekordzie jest przycisk „Uruchom proces”."
    )


def to_dict(view: ObjectListView) -> dict[str, Any]:
    return {
        "id": view.id,
        "object_id": view.object_id,
        "name": view.name,
        "columns": view.columns,
        "filters": view.filters,
        "run_action": view.run_action,
    }


def tree(view: ObjectListView) -> FilterGroup:
    return filter_expr.parse(view.filters or None)


def combine(view: ObjectListView, extra: FilterGroup | None) -> FilterGroup:
    """Filtr widoku I filtr użytkownika. Bez ponownej walidacji limitów: każde drzewo ma już swoje."""
    parts = [g for g in (tree(view), extra) if g is not None and g.items]
    return FilterGroup.model_construct(op="and", items=list(parts))


async def list_views(s: AsyncSession, object_id: str) -> list[ObjectListView]:
    rows = await s.scalars(select(ObjectListView).where(ObjectListView.object_id == object_id))
    return sorted(rows, key=lambda v: v.name.lower())


async def get_view(s: AsyncSession, object_id: str, view_id: str) -> ObjectListView:
    view = await s.get(ObjectListView, view_id)
    if view is None or view.object_id != object_id:
        raise NotFound("widok listy", view_id)
    return view


async def _check(
    s: AsyncSession, obj: ObjectDef, spec: ListViewSpec, except_id: str | None
) -> dict[str, Any]:
    """Nazwa wolna, kolumny i pola filtra istnieją w obiekcie. Zwraca filtr do zapisu."""
    others = [v for v in await list_views(s, obj.id) if v.id != except_id]
    if any(v.name.lower() == spec.name.lower() for v in others):
        raise ValidationFailed(
            "Popraw widok.",
            [Issue("objects.view_exists", "Widok o tej nazwie już istnieje.", "name")],
        )
    if except_id is None and len(others) >= MAX_VIEWS:
        raise Conflict("objects.views_limit", f"Najwyżej {MAX_VIEWS} widoków w obiekcie.")
    keys = {f["key"] for f in obj.fields if not f.get("hidden")}
    filters = as_tree(spec.filters)
    issues = [
        Issue("objects.unknown_field", f"Nieznane pole „{k}”.", "columns")
        for k in spec.columns
        if k not in keys
    ]
    issues += [
        Issue("objects.unknown_field", f"Nieznane pole „{c.field}”.", "filters")
        for c in filter_expr.conditions(filters)
        if c.field not in keys
    ]
    if len(set(spec.columns)) != len(spec.columns):
        issues.append(Issue("objects.view_columns", "Kolumny nie mogą się powtarzać.", "columns"))
    if issues:
        raise ValidationFailed("Popraw widok.", issues)
    return filters.model_dump()


def _audit(s: AsyncSession, actor: Principal, action: str, view: ObjectListView) -> None:
    audit.record(
        s,
        action=action,
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="object",
        target_id=view.object_id,
        data={"view_id": view.id, "name": view.name},
    )


async def save_view(
    s: AsyncSession,
    actor: Principal,
    obj: ObjectDef,
    spec: ListViewSpec,
    view_id: str | None = None,
) -> ObjectListView:
    """Nowy widok albo zmiana istniejącego. ``obj`` to opublikowana definicja (``service.get_live``)."""
    access.ensure_edit(actor, obj)
    view = await get_view(s, obj.id, view_id) if view_id else None
    filters = await _check(s, obj, spec, view_id)
    action = "object.view_update" if view else "object.view_create"
    if view is None:
        view = ObjectListView(object_id=obj.id)
        s.add(view)
    view.name, view.columns, view.run_action = spec.name, list(spec.columns), spec.run_action
    view.filters = filters
    await s.flush()
    _audit(s, actor, action, view)
    return view


async def _object(s: AsyncSession, object_id: str) -> ObjectDef:
    obj = await s.get(ObjectDef, object_id)
    if obj is None:
        raise NotFound("obiekt", object_id)
    return obj


async def delete_view(s: AsyncSession, actor: Principal, object_id: str, view_id: str) -> None:
    access.ensure_edit(actor, await _object(s, object_id))
    view = await get_view(s, object_id, view_id)
    _audit(s, actor, "object.view_delete", view)
    await s.delete(view)
    await s.flush()
