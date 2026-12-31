# SPDX-License-Identifier: LicenseRef-ABPM
"""Listy powiązane na widoku rekordu: rekordy obiektu podrzędnego wskazujące ten rekord polem „Odwołanie”.

Rekordy listy czyta zwykłe API rekordów obiektu podrzędnego z filtrem ``pole = id rekordu``."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, Issue, NotFound, ValidationFailed
from modules import audit
from modules.identity import Principal
from modules.objects import access
from modules.objects.models import ObjectDef, ObjectRelatedList
from modules.objects.spec import MAX_FIELDS

MAX_LISTS = 20


class RelatedColumn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field: str = Field(min_length=1, max_length=40, description="Klucz pola obiektu podrzędnego.")
    link: bool = Field(
        default=False,
        description=(
            "Hiperłącze: dla pola „Odwołanie” prowadzi do wskazanego rekordu, "
            "dla pozostałych do rekordu z listy."
        ),
    )


class RelatedListSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=80)
    child_object_id: str = Field(min_length=1, max_length=36)
    field: str = Field(
        min_length=1,
        max_length=40,
        description="Klucz pola „Odwołanie” obiektu podrzędnego, które wskazuje ten obiekt.",
    )
    columns: list[RelatedColumn] = Field(min_length=1, max_length=MAX_FIELDS)
    run_action: bool = Field(
        default=True, description="Czy na liście można uruchomić proces dla rekordów."
    )


def _published(obj: ObjectDef | None) -> list[dict[str, Any]]:
    """Widoczne pola opublikowanej wersji (nieopublikowany obiekt nie ma żadnych)."""
    if obj is None:
        return []
    return [f for f in obj.published_fields or [] if not f.get("hidden")]


def _points_at(f: dict[str, Any], object_id: str) -> bool:
    return f["type"] == "reference" and f.get("ref_object") == object_id


def to_dict(item: ObjectRelatedList, child: ObjectDef | None) -> dict[str, Any]:
    """Lista z polami obiektu podrzędnego. Kolumny usuniętych pól odpadają, ``broken``: nie ma już pola łączącego."""
    fields = _published(child)
    keys = {f["key"] for f in fields}
    return {
        "id": item.id,
        "object_id": item.object_id,
        "name": item.name,
        "child_object_id": item.child_object_id,
        "child_name": child.name if child else "",
        "field": item.field_key,
        "columns": [c for c in item.columns if c["field"] in keys],
        "run_action": item.run_action,
        "fields": fields,
        "broken": not any(
            f["key"] == item.field_key and _points_at(f, item.object_id) for f in fields
        ),
    }


async def candidates(s: AsyncSession, object_id: str) -> list[dict[str, Any]]:
    """Pary (obiekt podrzędny, pole „Odwołanie”), z których można zbudować listę."""
    rows = await s.scalars(select(ObjectDef).order_by(ObjectDef.name))
    return [
        {
            "object_id": child.id,
            "object_name": child.name,
            "field": f["key"],
            "field_label": f["label"],
            "fields": _published(child),
        }
        for child in rows
        for f in _published(child)
        if _points_at(f, object_id)
    ]


async def list_lists(s: AsyncSession, object_id: str) -> list[ObjectRelatedList]:
    rows = await s.scalars(
        select(ObjectRelatedList).where(ObjectRelatedList.object_id == object_id)
    )
    return sorted(rows, key=lambda v: (v.created_at, v.id))


async def describe(s: AsyncSession, item: ObjectRelatedList) -> dict[str, Any]:
    return to_dict(item, await s.get(ObjectDef, item.child_object_id))


async def get_list(s: AsyncSession, object_id: str, list_id: str) -> ObjectRelatedList:
    item = await s.get(ObjectRelatedList, list_id)
    if item is None or item.object_id != object_id:
        raise NotFound("lista powiązana", list_id)
    return item


async def _check(
    s: AsyncSession, obj: ObjectDef, spec: RelatedListSpec, except_id: str | None
) -> None:
    others = [v for v in await list_lists(s, obj.id) if v.id != except_id]
    if any(v.name.lower() == spec.name.lower() for v in others):
        raise ValidationFailed(
            "Popraw listę powiązaną.",
            [Issue("objects.related_exists", "Lista o tej nazwie już istnieje.", "name")],
        )
    if except_id is None and len(others) >= MAX_LISTS:
        raise Conflict(
            "objects.related_limit", f"Najwyżej {MAX_LISTS} list powiązanych w obiekcie."
        )
    fields = _published(await s.get(ObjectDef, spec.child_object_id))
    keys = {f["key"] for f in fields}
    if not any(f["key"] == spec.field and _points_at(f, obj.id) for f in fields):
        raise ValidationFailed(
            "Popraw listę powiązaną.",
            [
                Issue(
                    "objects.related_field",
                    "Wskaż opublikowany obiekt z polem „Odwołanie” do tego obiektu.",
                    "field",
                )
            ],
        )
    names = [c.field for c in spec.columns]
    issues = [
        Issue("objects.unknown_field", f"Nieznane pole „{k}”.", "columns")
        for k in names
        if k not in keys
    ]
    if len(set(names)) != len(names):
        issues.append(Issue("objects.view_columns", "Kolumny nie mogą się powtarzać.", "columns"))
    if issues:
        raise ValidationFailed("Popraw listę powiązaną.", issues)


def _audit(s: AsyncSession, actor: Principal, action: str, item: ObjectRelatedList) -> None:
    audit.record(
        s,
        action=action,
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="object",
        target_id=item.object_id,
        data={"related_id": item.id, "name": item.name},
    )


async def save_list(
    s: AsyncSession,
    actor: Principal,
    obj: ObjectDef,
    spec: RelatedListSpec,
    list_id: str | None = None,
) -> ObjectRelatedList:
    """Nowa lista albo zmiana istniejącej. ``obj`` to obiekt nadrzędny."""
    access.ensure_edit(actor, obj)
    child = await s.get(ObjectDef, spec.child_object_id)
    if child is not None:
        access.ensure_view(actor, child)
    item = await get_list(s, obj.id, list_id) if list_id else None
    await _check(s, obj, spec, list_id)
    action = "object.related_update" if item else "object.related_create"
    if item is None:
        item = ObjectRelatedList(object_id=obj.id)
        s.add(item)
    item.name, item.child_object_id, item.field_key = spec.name, spec.child_object_id, spec.field
    item.columns = [c.model_dump() for c in spec.columns]
    item.run_action = spec.run_action
    await s.flush()
    _audit(s, actor, action, item)
    return item


async def delete_list(s: AsyncSession, actor: Principal, object_id: str, list_id: str) -> None:
    parent = await s.get(ObjectDef, object_id)
    if parent is None:
        raise NotFound("obiekt", object_id)
    access.ensure_edit(actor, parent)
    item = await get_list(s, object_id, list_id)
    _audit(s, actor, "object.related_delete", item)
    await s.delete(item)
    await s.flush()
