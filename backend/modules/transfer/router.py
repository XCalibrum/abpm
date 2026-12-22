# SPDX-License-Identifier: LicenseRef-ABPM
"""API eksportu i importu elementów konfiguracji (uprawnienie zależy od rodzaju elementu)."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from app.deps import db_session, get_container
from modules import mcp_gateway
from modules.identity import Permission, Principal
from modules.identity.deps import current_user, require
from modules.transfer import packages, service
from modules.transfer import provider as provider_export

router = APIRouter(prefix="/transfer", tags=["transfer"])
#: Współdzielenie (paczki): podgląd i pobieranie osobno od tworzenia, importu i usuwania
sharing_view = require(Permission.SHARING_VIEW)
sharing_manage = require(Permission.SHARING_MANAGE)


def _check(kind: str, p: Principal) -> None:
    perm = service.PERMISSIONS.get(kind)
    if perm is None:
        raise NotFound("rodzaj elementu", kind)
    p.require(perm)


class PackageItem(BaseModel):
    kind: str
    id: str
    #: dołącz do paczki komentarze elementu (domyślnie nie)
    comments: bool = False


class PackageIn(BaseModel):
    name: str = Field(max_length=120)
    description: str = Field(default="", max_length=2000)
    items: list[PackageItem]
    with_dependencies: bool = True


class PackageUpdateIn(PackageIn):
    items: list[PackageItem] = []
    remove: list[int] = []


class ResolveIn(BaseModel):
    items: list[PackageItem]
    with_dependencies: bool = True


def _slim(found: dict[str, Any]) -> dict[str, Any]:
    return {
        "items": [{k: v for k, v in e.items() if k != "file"} for e in found["items"]],
        "external": found["external"],
    }


@router.get("/items")
async def list_items(
    kind: str,
    q: str = "",
    limit: int = 20,
    offset: int = 0,
    p: Principal = Depends(sharing_manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    return await packages.list_items(s, p, kind, q[:100], max(1, min(limit, 100)), max(0, offset))


@router.post("/resolve")
async def resolve_selection(
    body: ResolveIn, p: Principal = Depends(sharing_manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    found = await packages.resolve(
        s, p, [i.model_dump() for i in body.items], body.with_dependencies
    )
    return _slim(found)


@router.get("/packages")
async def list_packages(
    p: Principal = Depends(sharing_view), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return {"items": [packages.to_summary(x) for x in await packages.list_packages(s, p)]}


@router.post("/packages", status_code=201)
async def create_package(
    body: PackageIn, p: Principal = Depends(sharing_manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    pkg, external = await packages.create(
        s,
        p,
        body.name,
        body.description,
        [i.model_dump() for i in body.items],
        body.with_dependencies,
    )
    await s.commit()
    return {**packages.to_summary(pkg), "external": external}


@router.put("/packages/{package_id}")
async def update_package(
    package_id: str,
    body: PackageUpdateIn,
    p: Principal = Depends(sharing_manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    pkg, external = await packages.update(
        s,
        p,
        package_id,
        body.name,
        body.description,
        body.remove,
        [i.model_dump() for i in body.items],
        body.with_dependencies,
    )
    await s.commit()
    return {**packages.to_summary(pkg), "external": external}


@router.post("/packages/inspect")
async def inspect_package(
    body: dict[str, Any],
    p: Principal = Depends(sharing_manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    return await packages.inspect(s, p, body)


@router.post("/packages/import", status_code=201)
async def import_package(
    body: dict[str, Any],
    request: Request,
    p: Principal = Depends(sharing_manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    results = await packages.import_package(s, p, body)
    await s.commit()
    for (
        r
    ) in results:  # wykrycie narzędzi od razu tylko dla serwerów HTTP, stdio startuje na żądanie
        if r["kind"] == "mcp" and r["status"] == "created":
            server = await mcp_gateway.get_server(s, r["id"])
            if server.transport == "http":
                try:
                    await mcp_gateway.discover(s, server, gateway=get_container(request).services)
                    await s.commit()
                except (
                    Exception
                ):  # serwer może być jeszcze niedostępny: narzędzia wykryje wejście w jego kartę
                    await s.rollback()
    return {"results": [{k: v for k, v in r.items() if k != "id"} for r in results]}


@router.get("/packages/{package_id}")
async def get_package(
    package_id: str, p: Principal = Depends(sharing_view), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return packages.to_summary(await packages.get(s, p, package_id))


@router.get("/packages/{package_id}/download")
async def download_package(
    package_id: str, p: Principal = Depends(sharing_view), s: AsyncSession = Depends(db_session)
) -> Response:
    pkg = await packages.get(s, p, package_id)
    return JSONResponse(
        pkg.payload,
        headers={"Content-Disposition": _attachment(pkg.name)},
    )


@router.delete("/packages/{package_id}", status_code=204)
async def delete_package(
    package_id: str, p: Principal = Depends(sharing_manage), s: AsyncSession = Depends(db_session)
) -> Response:
    await s.delete(await packages.get(s, p, package_id))
    await s.commit()
    return Response(status_code=204)


def _safe_name(name: str) -> str:
    return re.sub(r"[^\w.-]+", "-", name, flags=re.UNICODE).strip("-")[:80] or "paczka"


def _attachment(name: str) -> str:
    """Nagłówek pobrania: nazwa ASCII dla starych przeglądarek i pełna (UTF-8, RFC 6266) dla reszty."""
    safe = _safe_name(name)
    ascii_name = safe.encode("ascii", "ignore").decode() or "paczka"
    return f"attachment; filename=\"{ascii_name}.json\"; filename*=UTF-8''{quote(safe)}.json"


def _attachment_as(file: str) -> str:
    return f'attachment; filename="{file}"'


@router.post("/bundle/import", status_code=201)
async def import_bundle(
    body: dict[str, Any],
    p: Principal = Depends(sharing_manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, list[str]]:
    result = await service.import_bundle(s, p, body)
    await s.commit()
    return result


@router.get("/agent/{item_id}/export/provider")
async def export_agent_provider(
    item_id: str,
    provider: str | None = None,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> Response:
    """Agent i jego skille jako archiwum ZIP w formacie dostawcy (domyślnie wykonawcy agenta)."""
    _check("agent", p)
    file, data = await provider_export.export_agent(s, p, item_id, provider)
    return Response(
        data, media_type="application/zip", headers={"Content-Disposition": _attachment_as(file)}
    )


@router.get("/{kind}/{item_id}/export")
async def export_item(
    kind: str,
    item_id: str,
    comments: bool = False,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    _check(kind, p)
    return await service.export_item(s, kind, item_id, p, with_comments=comments)


@router.post("/{kind}/import", status_code=201)
async def import_item(
    kind: str,
    body: dict[str, Any],
    request: Request,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, str]:
    _check(kind, p)
    created = await service.import_item(s, p, kind, body)
    await s.commit()
    if (
        kind == "mcp"
    ):  # wykrycie od razu tylko dla HTTP, polecenie stdio startuje dopiero na żądanie
        server = await mcp_gateway.get_server(s, created["id"])
        if server.transport == "http":
            await mcp_gateway.discover(s, server, gateway=get_container(request).services)
            await s.commit()
    return created
