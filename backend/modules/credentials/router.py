# SPDX-License-Identifier: LicenseRef-ABPM
"""API poświadczeń. Sekret jest tylko do zapisu — odpowiedzi zawierają wyłącznie metadane."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import db_session, get_container, page_params
from modules.credentials import Credential, service
from modules.identity import (
    Permission,
    Principal,
    ResourceMeta,
    access,
    audited_route,
    move_to_folder,
)
from modules.identity.deps import require, resource_guard

router = APIRouter(
    prefix="/credentials",
    tags=["credentials"],
    route_class=audited_route(Credential),
    dependencies=[Depends(resource_guard(Credential, "cred_id", "poświadczenie"))],
)
manage = require(Permission.CREDENTIAL_MANAGE)


async def _with_usage(
    request: Request, s: AsyncSession, cred: Credential, p: Principal
) -> dict[str, Any]:
    used_by: list[str] = []
    # nazwy miejsc użycia (mogą być prywatne) widzi tylko ten, kto może zmieniać poświadczenie
    if access.can_edit(p, cred.owner_id):
        for check in get_container(request).credential_usage:
            used_by.extend(await check(s, cred.id))
    return {**service.to_dict(cred), "used_by": sorted(used_by)}


class CredentialIn(BaseModel):
    name: str = Field(max_length=200)
    kind: str = Field(max_length=40)
    secret: dict[str, str] = Field(max_length=10)
    meta: dict[str, str] = Field(default_factory=dict, max_length=10)


class RotateIn(BaseModel):
    secret: dict[str, str] = Field(max_length=10)
    meta: dict[str, str] | None = None
    kind: str | None = Field(default=None, max_length=40)


class RenameIn(BaseModel):
    name: str = Field(max_length=200)


@router.get("")
async def list_credentials(
    request: Request,
    q: str = "",
    kind: str | None = None,
    limit: int = 50,
    offset: int = 0,
    scope: str = "all",
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    limit, offset = page_params(limit, offset, 100)
    rows, total = await service.search(s, q[:100], kind, limit, offset, actor=p, scope=scope)
    return {"items": [await _with_usage(request, s, c, p) for c in rows], "total": total}


@router.get("/kinds")
async def list_kinds(_: Principal = Depends(manage)) -> dict[str, Any]:
    return {
        "items": [
            {
                "kind": k,
                "secret_fields": sorted(v[0]),
                "meta_required": sorted(v[2]),
                "meta_optional": sorted(v[3]),
            }
            for k, v in service.KINDS.items()
        ]
    }


@router.post("", status_code=201)
async def create_credential(
    body: CredentialIn, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    cred = await service.create(
        s, name=body.name, kind=body.kind, secret=body.secret, meta=body.meta, actor=p
    )
    await s.commit()
    return service.to_dict(cred)


@router.get("/{cred_id}")
async def get_credential(
    cred_id: str,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    return await _with_usage(request, s, await service.get(s, cred_id), p)


@router.patch("/{cred_id}/meta")
async def credential_meta(
    cred_id: str,
    body: ResourceMeta,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Folder poświadczenia (przeciągnięcie kafelka) i widoczność."""
    cred = await service.get(s, cred_id)
    await move_to_folder(s, p, cred, body)
    await s.commit()
    return await _with_usage(request, s, cred, p)


@router.patch("/{cred_id}")
async def rename_credential(
    cred_id: str,
    body: RenameIn,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    cred = await service.rename(s, cred_id, body.name, p)
    await s.commit()
    return service.to_dict(cred)


@router.put("/{cred_id}/secret")
async def rotate_credential(
    cred_id: str,
    body: RotateIn,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    cred = await service.rotate(s, cred_id, body.secret, p, body.meta, body.kind)
    await s.commit()
    return service.to_dict(cred)


@router.delete("/{cred_id}", status_code=204)
async def delete_credential(
    cred_id: str,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> None:
    await service.delete(s, cred_id, p, get_container(request).credential_usage)
    await s.commit()
