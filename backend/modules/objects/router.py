# SPDX-License-Identifier: LicenseRef-ABPM
"""API definicji obiektów (uprawnienie ``object.manage``)."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import filter_expr
from app.core.errors import Forbidden, Issue, ValidationFailed
from app.core.filter_expr import FilterGroup
from app.core.revision import guarded
from app.deps import db_session, get_container, page_params
from modules import audit
from modules.identity import FolderMeta, Permission, Principal, audited_route, move_to_folder
from modules.identity.deps import current_user, require
from modules.objects import access, external, formula, portable, records, related, service, views
from modules.objects.models import ObjectDef
from modules.objects.spec import (
    MAX_LAYOUTS,
    MAX_RULES,
    Booking,
    External,
    ObjectSpec,
    RecordLayout,
    ValidationRule,
)

router = APIRouter(prefix="/objects", tags=["objects"], route_class=audited_route(ObjectDef))
manage = require(Permission.OBJECT_MANAGE)
view = require(Permission.OBJECT_VIEW)
record_view = require(Permission.RECORD_VIEW)
record_manage = require(Permission.RECORD_MANAGE)


async def definition_view(p: Principal = Depends(current_user)) -> Principal:
    """Definicje obiektów (pola, widoki, listy powiązane) czyta też ten, kto tylko przegląda rekordy."""
    if not (p.can(Permission.OBJECT_VIEW) or p.can(Permission.RECORD_VIEW)):
        raise Forbidden()
    return p


def _out(p: Principal, obj: ObjectDef, data: dict[str, Any]) -> dict[str, Any]:
    """``editable``: czy ten użytkownik może zmieniać definicję i udostępnienie."""
    return {**data, "editable": access.can_edit(p, obj)}


async def _live(s: AsyncSession, p: Principal, object_id: str) -> ObjectDef:
    return service.live(await access.load(s, p, object_id))


def _visible(p: Principal) -> Callable[[ObjectDef], bool]:
    return lambda target: access.can_view(p, target)


@router.get("")
async def list_objects(
    q: str = "",
    limit: int = 50,
    offset: int = 0,
    folder_id: str | None = None,
    api: bool = False,
    ids: str | None = Query(default=None, max_length=4000),
    p: Principal = Depends(definition_view),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """``api=true``: tylko obiekty z włączonym API. ``ids``: wskazane obiekty (po przecinku), bez względu na ``api``."""
    limit, offset = page_params(limit, offset, 100)
    rows, total = await service.search(
        s,
        q[:100],
        limit,
        offset,
        folder_id,
        api_only=api and ids is None,
        ids=None if ids is None else [x for x in ids.split(",") if x],
        viewer=p,
    )
    return {"items": [_out(p, r, service.summary(r)) for r in rows], "total": total}


@router.post("/import", status_code=201)
async def import_object(
    body: dict[str, Any], p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Nowy obiekt z pliku ``abpm.object/1`` (bez rekordów)."""
    obj = await portable.import_object(s, p, body)
    await s.commit()
    return _out(p, obj, service.to_dict(obj))


@router.post("", status_code=201)
async def create_object(
    body: ObjectSpec, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    obj = await service.create(s, p, body)
    await s.commit()
    return _out(p, obj, service.to_dict(obj))


class ExternalPreviewIn(BaseModel):
    #: ``key`` może być pusty: odpowiedź proponuje klucz tabeli
    external: dict[str, Any]


@router.post("/external/preview")
async def preview_external(
    body: ExternalPreviewIn,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Kolumny źródła i proponowane pola obiektu zewnętrznego."""
    given = {**body.external, "key": body.external.get("key") or ["?"]}
    try:
        source = External.model_validate(given)
    except ValidationError as e:
        message = e.errors()[0]["msg"].removeprefix("Value error, ")
        raise ValidationFailed(message, [Issue("objects.external", message, "external")]) from None
    columns, key = await external.columns_of(s, p, source)
    await s.commit()
    return {"columns": columns, "key": key, "fields": external.suggest(columns)}


@router.put("/{object_id}/external")
async def update_external(
    object_id: str,
    body: External,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Źródło i prawa zapisu obiektu zewnętrznego (działa od razu, bez publikacji)."""
    obj = await service.set_external(s, p, object_id, body)
    await s.commit()
    return _out(p, obj, service.to_dict(obj))


@router.get("/{object_id}/export")
async def export_object(
    object_id: str, p: Principal = Depends(view), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return portable.export_object(await access.load(s, p, object_id))


settings_perm = require(Permission.SETTINGS_MANAGE)


@router.get("/vector-index")
async def vector_index_status(
    request: Request, _: Principal = Depends(settings_perm), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Stan indeksu „Dane z XBPM”: rekordy, wpisy, wpisy z wektorem, ostatnia zmiana, ostatni błąd osadzeń."""
    return await get_container(request).vectors.status(s)


@router.post("/vector-index/rebuild")
async def vector_index_rebuild(
    request: Request, _: Principal = Depends(settings_perm), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Przebudowa indeksu od zera (np. po zmianie modelu osadzeń)."""
    index = get_container(request).vectors
    await s.close()
    await index.rebuild()
    async with index.sessionmaker() as fresh:
        return await index.status(fresh)


@router.get("/{object_id}")
async def get_object(
    object_id: str,
    live: bool = False,
    p: Principal = Depends(definition_view),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Szkic pól (edytor) albo, z ``live=true``, opublikowane pola (wprowadzanie i przeglądanie rekordów)."""
    obj = await access.load(s, p, object_id)
    if not live:
        return _out(p, obj, service.to_dict(obj))
    return _out(
        p, obj, {**service.to_dict(obj), "fields": service.to_dict(service.live(obj))["fields"]}
    )


@router.patch("/{object_id}/meta")
async def object_meta(
    object_id: str,
    body: FolderMeta,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Folder obiektu (przeciągnięcie kafelka)."""
    item = await service.get(s, object_id)
    await move_to_folder(s, p, item, body)
    await s.commit()
    return _out(p, item, service.to_dict(item))


class ApiIn(BaseModel):
    enabled: bool


@router.put("/{object_id}/api")
async def object_api(
    object_id: str,
    body: ApiIn,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Czy rekordy obiektu można pobierać przez API zewnętrzne (działa od razu, bez publikacji)."""
    obj = await service.set_api(s, p, object_id, body.enabled)
    await s.commit()
    return _out(p, obj, service.to_dict(obj))


@router.put("/{object_id}/booking")
async def update_booking(
    object_id: str,
    body: Booking,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Rezerwacje bez nakładania (działa od razu, bez publikacji). Pusty ``start_field`` wyłącza."""
    obj = await service.set_booking(s, p, object_id, body)
    await s.commit()
    return _out(p, obj, service.to_dict(obj))


@router.put("/{object_id}")
async def update_object(
    object_id: str,
    body: ObjectSpec,
    base: str | None = Query(default=None, max_length=32),
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    access.ensure_edit(p, await service.get(s, object_id))
    async with guarded(
        s,
        ObjectDef,
        object_id,
        base,
        service.content,
        kind="objects",
        what="obiekt",
        subject="Obiekt zmienił się",
    ):
        obj = await service.update(s, p, object_id, body)
    await s.commit()
    return _out(p, obj, service.to_dict(obj))


class LayoutsIn(BaseModel):
    layouts: list[RecordLayout] = Field(max_length=MAX_LAYOUTS)


@router.put("/{object_id}/layouts")
async def update_layouts(
    object_id: str,
    body: LayoutsIn,
    base: str | None = Query(default=None, max_length=32),
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """``base`` to ``layouts_revision``: układy mają wersję osobną od pól."""
    access.ensure_edit(p, await service.get(s, object_id))
    async with guarded(
        s,
        ObjectDef,
        object_id,
        base,
        service.layouts_content,
        kind="objects",
        what="obiekt",
        subject="Układy rekordu zmieniły się",
    ):
        obj = await service.set_layouts(s, p, object_id, body.layouts)
    await s.commit()
    return _out(p, obj, service.to_dict(obj))


class RulesIn(BaseModel):
    rules: list[ValidationRule] = Field(max_length=MAX_RULES)


@router.put("/{object_id}/rules")
async def update_rules(
    object_id: str,
    body: RulesIn,
    base: str | None = Query(default=None, max_length=32),
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Reguły walidacji (działają od razu, bez publikacji). ``base`` to ``rules_revision``."""
    access.ensure_edit(p, await service.get(s, object_id))
    async with guarded(
        s,
        ObjectDef,
        object_id,
        base,
        service.rules_content,
        kind="objects",
        what="obiekt",
        subject="Reguły walidacji zmieniły się",
    ):
        obj = await service.set_rules(s, p, object_id, body.rules)
    await s.commit()
    return _out(p, obj, service.to_dict(obj))


class FormulaIn(BaseModel):
    formula: str = Field(max_length=formula.MAX_CHARS)


@router.post("/{object_id}/rules/check")
async def check_formula(
    object_id: str,
    body: FormulaIn,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, str]:
    """Czy formuła jest poprawna na polach obiektu (pusty ``error`` = tak)."""
    obj = await access.load(s, p, object_id)
    try:
        names = formula.parse(body.formula).names
    except formula.FormulaError as exc:
        return {"error": str(exc)}
    unknown = sorted(names - {f["key"] for f in obj.fields if not f.get("hidden")})
    return {"error": f"Nie ma pola „{unknown[0]}”." if unknown else ""}


@router.delete("/{object_id}", status_code=204)
async def delete_object(
    object_id: str, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> None:
    await service.delete(s, p, object_id)
    await s.commit()


publish_perm = manage


class PublishIn(BaseModel):
    note: str = Field(default="", max_length=500)


@router.post("/{object_id}/publish")
async def publish_object(
    object_id: str,
    body: PublishIn,
    p: Principal = Depends(publish_perm),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    obj = await service.publish(s, p, object_id, body.note)
    await s.commit()
    return _out(p, obj, service.to_dict(obj))


@router.post("/{object_id}/versions/{version}/restore")
async def restore_object_version(
    object_id: str,
    version: int,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    obj = await service.restore(s, p, object_id, version)
    await s.commit()
    return _out(p, obj, service.to_dict(obj))


@router.post("/{object_id}/discard-draft")
async def discard_object_draft(
    object_id: str, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    obj = await service.discard_draft(s, p, object_id)
    await s.commit()
    return _out(p, obj, service.to_dict(obj))


@router.get("/{object_id}/versions")
async def list_versions(
    object_id: str, p: Principal = Depends(view), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    obj = await access.load(s, p, object_id)
    rows = await service.versions(s, object_id)
    return {
        "published_version": obj.published_version,
        "items": [
            {
                "version": v.version,
                "note": v.note,
                "fields": v.fields,
                "created_at": v.created_at.isoformat(),
            }
            for v in rows
        ],
    }


class RecordIn(BaseModel):
    data: dict[str, Any]


def _filters(raw: str) -> FilterGroup | None:
    """Filtr jako JSON w parametrze zapytania: drzewo ``{"op":"and","items":[{"field","op","value"}, {"op":"or",...}]}``
    albo dawna lista ``[{"field":"segment","op":"eq","value":"A","group":0}]``."""
    if not raw:
        return None
    try:
        return filter_expr.parse(json.loads(raw))
    except (ValueError, TypeError):
        raise ValidationFailed(
            "Popraw filtr.",
            [Issue("objects.bad_filter", "Filtr ma niepoprawny format.", "filters")],
        ) from None


@router.get("/{object_id}/views")
async def list_list_views(
    object_id: str, p: Principal = Depends(definition_view), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    await access.load(s, p, object_id)
    return {"items": [views.to_dict(v) for v in await views.list_views(s, object_id)]}


@router.post("/{object_id}/views", status_code=201)
async def create_list_view(
    object_id: str,
    body: views.ListViewSpec,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    view = await views.save_view(s, p, await _live(s, p, object_id), body)
    await s.commit()
    return views.to_dict(view)


@router.put("/{object_id}/views/{view_id}")
async def update_list_view(
    object_id: str,
    view_id: str,
    body: views.ListViewSpec,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    view = await views.save_view(s, p, await _live(s, p, object_id), body, view_id)
    await s.commit()
    return views.to_dict(view)


@router.delete("/{object_id}/views/{view_id}", status_code=204)
async def delete_list_view(
    object_id: str,
    view_id: str,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> None:
    await views.delete_view(s, p, object_id, view_id)
    await s.commit()


@router.get("/{object_id}/related-lists")
async def list_related_lists(
    object_id: str, p: Principal = Depends(definition_view), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    await access.load(s, p, object_id)
    rows = await related.list_lists(s, object_id)
    hidden = await access.hidden_from(s, p)
    return {
        "items": [await related.describe(s, v) for v in rows if v.child_object_id not in hidden]
    }


@router.get("/{object_id}/related-candidates")
async def related_candidates(
    object_id: str, p: Principal = Depends(view), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    await access.load(s, p, object_id)
    hidden = await access.hidden_from(s, p)
    found = await related.candidates(s, object_id)
    return {"items": [c for c in found if c["object_id"] not in hidden]}


@router.post("/{object_id}/related-lists", status_code=201)
async def create_related_list(
    object_id: str,
    body: related.RelatedListSpec,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    item = await related.save_list(s, p, await service.get(s, object_id), body)
    await s.commit()
    return await related.describe(s, item)


@router.put("/{object_id}/related-lists/{list_id}")
async def update_related_list(
    object_id: str,
    list_id: str,
    body: related.RelatedListSpec,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    item = await related.save_list(s, p, await service.get(s, object_id), body, list_id)
    await s.commit()
    return await related.describe(s, item)


@router.delete("/{object_id}/related-lists/{list_id}", status_code=204)
async def delete_related_list(
    object_id: str,
    list_id: str,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> None:
    await related.delete_list(s, p, object_id, list_id)
    await s.commit()


@router.get("/{object_id}/records")
async def list_records(
    object_id: str,
    view: str = "",
    filters: str = "",
    sort: str = "",
    desc: bool = False,
    limit: int = 50,
    offset: int = 0,
    p: Principal = Depends(record_view),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    obj = await _live(s, p, object_id)
    limit, offset = page_params(limit, offset, 200)
    tree = _filters(filters)
    if view:
        tree = views.combine(await views.get_view(s, object_id, view), tree)
    rows, total = await records.query_records(
        s, obj, filters=tree, sort=sort or None, desc=desc, limit=limit, offset=offset
    )
    refs = await records.labels_for(s, obj, rows, _visible(p))
    if obj.external:
        await s.commit()  # ślad użycia poświadczenia
    return {
        "items": [records.record_dict(r) for r in rows],
        "total": total,
        "refs": refs,
    }


@router.get("/{object_id}/records/{record_id}/access")
async def record_access(
    object_id: str,
    record_id: str,
    limit: int = 50,
    offset: int = 0,
    p: Principal = Depends(record_view),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Historia dostępu do rekordu: odczyty przez agentów i kroki procesów (z ``run_id`` przebiegu) oraz zmiany."""
    obj = await _live(s, p, object_id)
    await records.get_record(s, obj, record_id)
    limit, offset = page_params(limit, offset, 200)
    rows, total = await audit.query(
        s,
        audit.AuditQuery(target_type="object_record", target_id=external.audit_id(record_id)),
        limit=limit,
        offset=offset,
    )
    return {"items": [audit.to_dict(r) for r in rows], "total": total}


@router.get("/{object_id}/records.csv")
async def export_records(
    object_id: str,
    view: str = "",
    filters: str = "",
    p: Principal = Depends(record_view),
    s: AsyncSession = Depends(db_session),
) -> Response:
    """Z ``view``: filtr widoku i tylko jego kolumny w jego kolejności."""
    obj = await _live(s, p, object_id)
    tree, columns = _filters(filters), None
    if view:
        found = await views.get_view(s, object_id, view)
        tree, columns = views.combine(found, tree), found.columns
    text, truncated = await records.export_csv(s, obj, tree, columns)
    headers = {"Content-Disposition": f'attachment; filename="{obj.key}.csv"'}
    if truncated:
        headers["X-Export-Truncated"] = "1"
    return Response(text, media_type="text/csv; charset=utf-8", headers=headers)


@router.post("/{object_id}/records", status_code=201)
async def create_record(
    object_id: str,
    body: RecordIn,
    p: Principal = Depends(record_manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    obj = await _live(s, p, object_id)
    rec = await records.create_record(s, obj, body.data, created_by=p.user_id)
    await s.commit()
    return records.record_dict(rec)


@router.get("/{object_id}/records/{record_id}")
async def get_record(
    object_id: str,
    record_id: str,
    p: Principal = Depends(record_view),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    obj = await _live(s, p, object_id)
    rec = await records.get_record(s, obj, record_id)
    return {
        **records.record_dict(rec),
        "refs": await records.labels_for(s, obj, [rec], _visible(p)),
    }


@router.put("/{object_id}/records/{record_id}")
async def update_record(
    object_id: str,
    record_id: str,
    body: RecordIn,
    p: Principal = Depends(record_manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    obj = await _live(s, p, object_id)
    rec = await records.update_record(s, obj, record_id, body.data, actor_id=p.user_id)
    await s.commit()
    return records.record_dict(rec)


@router.delete("/{object_id}/records/{record_id}", status_code=204)
async def delete_record(
    object_id: str,
    record_id: str,
    p: Principal = Depends(record_manage),
    s: AsyncSession = Depends(db_session),
) -> None:
    obj = await _live(s, p, object_id)
    await records.delete_record(s, obj, record_id, actor_id=p.user_id)
    await s.commit()
