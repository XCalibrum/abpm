# SPDX-License-Identifier: LicenseRef-ABPM
"""Wspólne dla zasobów (procesy, agenci): filtr listy „Moje / Publiczne”, folder, tag, szukanie; zmiana metadanych."""

from __future__ import annotations

import json
from collections.abc import Callable, Coroutine, Iterable
from typing import Any

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel, Field
from sqlalchemy import Select, delete, event, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from modules.identity import access, folders
from modules.identity.models import Audited, ResourceGroupShare, ResourceShare, Shared, User
from modules.identity.service import Principal


def apply_filters(
    stmt: Select[Any],
    model: Any,
    p: Principal,
    *,
    scope: str = "all",
    folder_id: str | None = None,
    tag: str | None = None,
    q: str = "",
    ids: list[str] | None = None,
) -> Select[Any]:
    """Lista zasobów: widoczne dla użytkownika (+ „moje”, „publiczne”, folder, tag, nazwa)."""
    clause = access.visible_clause(model, p)
    if clause is not None:
        stmt = stmt.where(clause)
    if ids is not None:
        stmt = stmt.where(model.id.in_(ids))
    if scope == "mine":
        stmt = stmt.where(model.owner_id == p.user_id)
    elif scope == "public":
        stmt = stmt.where(model.visibility == "public")
    if folder_id == "root":
        stmt = stmt.where(model.folder_id.is_(None))
    elif folder_id:
        stmt = stmt.where(model.folder_id == folder_id)
    if tag:
        # tagi to krótka lista JSON — dopasowanie po tekście z cudzysłowami (bez rozszerzeń bazy)
        stmt = stmt.where(
            func.lower(func.cast(model.tags, type_=_text())).like(f'%"{tag.lower()}"%')
        )
    if q.strip():
        label = model.name if hasattr(model, "name") else model.title
        stmt = stmt.where(func.lower(label).like(f"%{q.strip().lower()}%"))
    return stmt


def _text() -> Any:
    from sqlalchemy import Text

    return Text()


async def set_meta(
    s: AsyncSession,
    p: Principal,
    resource: Any,
    *,
    visibility: str | None = None,
    folder_id: str | bool | None = False,
    tags: list[str] | None = None,
) -> None:
    """Zmiana widoczności, folderu i tagów (tylko właściciel/administrator). ``folder_id=None`` — katalog główny."""
    if folder_id is not False:
        if folder_id:
            folder = await folders.get(s, p, str(folder_id))
            if folder.owner_id != resource.owner_id or folder.scope != resource.folder_scope:
                from app.core.errors import NotFound

                raise NotFound("folder", str(folder_id))
        resource.folder_id = folder_id or None
    if tags is not None:
        resource.tags = access.normalize_tags(tags)
    if visibility is not None:
        resource.visibility = visibility
    await s.flush()


class FolderMeta(BaseModel):
    """Treść ``PATCH …/meta`` zasobów, które mają tylko folder (usługi, poświadczenia, serwery MCP)."""

    folder_id: str | None = Field(default=None, max_length=36)
    clear_folder: bool = False


class ResourceMeta(FolderMeta):
    """``PATCH …/meta`` zasobów z folderem i widocznością (usługi, poświadczenia, serwery MCP, wyzwalacze)."""

    visibility: access.Visibility | None = None


async def move_to_folder(s: AsyncSession, p: Principal, resource: Any, body: FolderMeta) -> None:
    await set_meta(
        s,
        p,
        resource,
        folder_id=None if body.clear_folder else (body.folder_id or False),
        visibility=getattr(body, "visibility", None),
    )


# --- twórca i ostatni edytujący (domieszka ``Audited``) ---

ACTOR_KEY = "actor_id"


def set_actor(s: AsyncSession, user_id: str | None) -> None:
    """Zapamiętuje, kto zapisuje w tej sesji (``current_user``, ``builder.actor_for``)."""
    if user_id:
        s.info[ACTOR_KEY] = user_id


@event.listens_for(Session, "before_flush")
def _stamp_audited(session: Session, _ctx: Any, _instances: Any) -> None:
    """Jedyne miejsce ustawiające ``created_by`` i ``updated_by``. Bez aktora twórcą jest właściciel rekordu."""
    actor: str | None = session.info.get(ACTOR_KEY)
    for obj in session.new:
        if isinstance(obj, Audited):
            if obj.created_by is None:
                obj.created_by = actor or getattr(obj, "owner_id", None)
            if obj.updated_by is None:
                obj.updated_by = obj.created_by
    gone = [getattr(o, "id") for o in session.deleted if isinstance(o, Shared)]
    if gone:  # dostęp wskazanych osób znika razem z zasobem
        session.execute(delete(ResourceShare).where(ResourceShare.resource_id.in_(gone)))
        session.execute(
            delete(ResourceGroupShare).where(ResourceGroupShare.resource_id.in_(gone))
        )
    if actor:
        for obj in session.dirty:
            if isinstance(obj, Audited) and session.is_modified(obj):
                obj.updated_by = actor


async def user_names(s: AsyncSession, entities: Iterable[Any]) -> dict[str, str]:
    """Nazwy twórców i edytujących jednym zapytaniem na listę (bez N+1)."""
    ids = {
        uid
        for e in entities
        for uid in (getattr(e, "created_by", None), getattr(e, "updated_by", None))
        if uid
    }
    if not ids:
        return {}
    rows = await s.execute(select(User.id, User.display_name).where(User.id.in_(ids)))
    return {uid: name for uid, name in rows.all()}


def audit_dict(entity: Any, names: dict[str, str]) -> dict[str, Any]:
    """Pola do odpowiedzi API: ``created_by``/``updated_by`` jako ``{id, name}`` (albo ``null``) i daty."""

    def ref(uid: str | None) -> dict[str, str] | None:
        return {"id": uid, "name": names.get(uid, "")} if uid and uid in names else None

    return {
        "created_by": ref(entity.created_by),
        "updated_by": ref(entity.updated_by),
        "created_at": entity.created_at.isoformat(),
        "updated_at": entity.updated_at.isoformat(),
    }


async def audit_of(s: AsyncSession, entity: Any) -> dict[str, Any]:
    return audit_dict(entity, await user_names(s, [entity]))


async def attach_audit(s: AsyncSession, models: tuple[Any, ...], payload: Any) -> None:
    """Dokleja twórcę i edytującego do odpowiedzi (jeden obiekt z ``id`` albo ``{"items": [...]}``).
    Nazwy użytkowników jednym zapytaniem na odpowiedź."""
    if not isinstance(payload, dict):
        return
    rows = (
        [r for r in payload["items"] if isinstance(r, dict)]
        if isinstance(payload.get("items"), list)
        else [payload]
    )
    ids = {r["id"] for r in rows if isinstance(r.get("id"), str)}
    if not ids:
        return
    found: dict[str, Any] = {}
    for model in models:
        for entity in await s.scalars(select(model).where(model.id.in_(ids))):
            found[entity.id] = entity
    if not found:
        return
    names = await user_names(s, found.values())
    for row in rows:
        entity = found.get(str(row.get("id")))
        if entity is not None:
            row.update(audit_dict(entity, names))


def audited_route(*models: Any) -> type[APIRoute]:
    """Klasa tras routera: do każdej odpowiedzi JSON o elementach z ``models`` dokłada pola twórcy i edytującego.
    Jedno miejsce zamiast zmian w każdym serializerze (nowy endpoint dostaje je automatycznie)."""

    class AuditedRoute(APIRoute):
        def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
            original = super().get_route_handler()

            async def handler(request: Request) -> Response:
                response = await original(request)
                if (
                    request.method == "DELETE"
                    or response.status_code >= 300
                    or "export" in request.url.path
                    or response.media_type != "application/json"
                    or not response.body
                ):
                    return response
                payload = json.loads(bytes(response.body))
                sessionmaker = request.app.state.container.db.sessionmaker
                async with sessionmaker() as s:
                    await attach_audit(s, models, payload)
                headers = {
                    k: v for k, v in response.headers.items() if k.lower() != "content-length"
                }
                return JSONResponse(payload, status_code=response.status_code, headers=headers)

            return handler

    return AuditedRoute
