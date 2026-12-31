# SPDX-License-Identifier: LicenseRef-ABPM
"""Trasy API danych.

- ``/api/ext/v1/objects...`` i ``/v1/data/openapi.json``: token klienta API (client credentials) albo token osoby
  z zakresem ``data.read``, także przez most,
- ``/api/ext/api-clients``: klienci API w Ustawieniach (sesja, ``settings.manage``), nigdy przez most.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError
from app.core.ratelimit import RateLimiter
from app.deps import db_session
from app.version import VERSION
from modules import triggers
from modules.external_api import data_api, data_clients
from modules.external_api.deps import api_base, ensure_enabled, scope, unauthorized, web_base
from modules.identity import Permission, Principal
from modules.identity.deps import require

log = logging.getLogger("abpm.ext")

v1 = APIRouter()
admin = APIRouter(prefix="/api-clients")
manage = require(Permission.SETTINGS_MANAGE)
_user_scope = scope(data_clients.SCOPE)
#: odczyty na minutę jednego klienta albo osoby
_reads = RateLimiter(600)


async def reader(request: Request, s: AsyncSession = Depends(db_session)) -> data_api.Reader:
    header = request.headers.get("authorization", "")
    token = header[7:].strip() if header.lower().startswith("bearer ") else ""
    if token and data_clients.is_data_token(token):
        await ensure_enabled(request, s)
        try:
            client = await data_clients.verify(s, token)
        except triggers.AuthRejected as exc:
            log.info("Token klienta API odrzucony: %s", exc.reason)
            raise unauthorized() from None
        found = data_api.Reader(
            actor_id=client.id, allowed=await data_clients.allowed_objects(s, client)
        )
    else:
        caller = await _user_scope(request, s)
        found = data_api.Reader(actor_id=caller.principal.user_id, principal=caller.principal)
    if not _reads.allow(found.actor_id):
        raise DomainError(
            "ext.rate_limited",
            "Zbyt wiele żądań. Zwolnij.",
            status_code=429,
            headers={"Retry-After": "60"},
        )
    return found


@v1.get("/objects")
async def list_objects(
    who: data_api.Reader = Depends(reader), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Obiekty, których rekordy ten token może pobierać, z polami."""
    return {"items": [data_api.describe(o) for o in await data_api.readable(s, who)]}


@v1.get("/objects/{object_ref}/records")
async def list_records(
    object_ref: str,
    filters: list[str] = Query(default=[], alias="filter", max_length=data_api.MAX_FILTERS),
    sort: str = Query(default="", max_length=40),
    desc: bool = False,
    limit: int = Query(default=50, ge=1, le=data_api.MAX_PAGE),
    offset: int = Query(default=0, ge=0),
    updated_after: datetime | None = None,
    who: data_api.Reader = Depends(reader),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Strona rekordów obiektu (``object_ref`` to ApiName albo id). Filtry ``pole:operator:wartość``."""
    obj = await data_api.find(s, who, object_ref)
    return await data_api.query(
        s,
        obj,
        who,
        filters=filters,
        sort=sort,
        desc=desc,
        limit=limit,
        offset=offset,
        updated_after=updated_after,
    )


@v1.get("/objects/{object_ref}/records/{record_id}")
async def read_record(
    object_ref: str,
    record_id: str,
    who: data_api.Reader = Depends(reader),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    obj = await data_api.find(s, who, object_ref)
    return await data_api.read(s, obj, who, record_id)


async def _document(request: Request, s: AsyncSession, who: data_api.Reader) -> dict[str, Any]:
    return data_api.openapi(
        await data_api.readable(s, who),
        server=f"{await api_base(request, s)}/api/ext",
        authorize_url=f"{await web_base(request, s)}/oauth/authorize",
        version=f"1 ({VERSION})",
    )


@v1.get("/data/openapi.json", include_in_schema=False)
async def data_openapi(
    request: Request,
    who: data_api.Reader = Depends(reader),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Opis OpenAPI z polami obiektów, które widzi ten token."""
    return await _document(request, s, who)


# --- klienci API (Ustawienia) ----------------------------------------------------------------------


class ClientIn(BaseModel):
    name: str = Field(max_length=80)
    object_ids: list[str] = Field(default_factory=list, max_length=data_clients.MAX_OBJECTS)


@admin.get("")
async def list_clients(
    object_id: str | None = Query(default=None, max_length=36),
    _: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    rows = await data_clients.list_clients(s, object_id)
    return {"items": [await data_clients.to_dict(s, r) for r in rows]}


@admin.post("", status_code=201)
async def create_client(
    body: ClientIn, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Sekret jest tylko w tej odpowiedzi."""
    client, secret = await data_clients.create(s, p, body.name, body.object_ids)
    await s.commit()
    return {**await data_clients.to_dict(s, client), "client_secret": secret}


@admin.get("/{row_id}")
async def get_client(
    row_id: str, _: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return await data_clients.to_dict(s, await data_clients.get(s, row_id))


@admin.put("/{row_id}")
async def update_client(
    row_id: str,
    body: ClientIn,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    client = await data_clients.update(s, p, row_id, body.name, body.object_ids)
    await s.commit()
    return await data_clients.to_dict(s, client)


@admin.post("/{row_id}/secret")
async def rotate_secret(
    row_id: str, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    client, secret = await data_clients.new_secret(s, p, row_id)
    await s.commit()
    return {**await data_clients.to_dict(s, client), "client_secret": secret}


@admin.delete("/{row_id}/objects/{object_id}", status_code=204)
async def detach_object(
    row_id: str,
    object_id: str,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> None:
    await data_clients.detach(s, p, row_id, object_id)
    await s.commit()


@admin.delete("/{row_id}", status_code=204)
async def delete_client(
    row_id: str, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> None:
    await data_clients.delete(s, p, row_id)
    await s.commit()


@admin.get("/{row_id}/openapi.json", include_in_schema=False)
async def client_openapi(
    row_id: str,
    request: Request,
    _: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Ten sam opis OpenAPI, który widzi klient, do pobrania w przeglądarce."""
    client = await data_clients.get(s, row_id)
    who = data_api.Reader(actor_id=client.id, allowed=await data_clients.allowed_objects(s, client))
    return await _document(request, s, who)
