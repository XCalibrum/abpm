# SPDX-License-Identifier: LicenseRef-ABPM
"""API biblioteki plików. Podgląd i pobieranie: ``library.view``, zmiany (folder, widoczność, usunięcie): ``library.manage``.

Plik widzi właściciel i osoby, którym go udostępniono. Pobranie zawsze jako załącznik, obraz tylko przez ``<img>``.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from app.deps import db_session, get_container, page_params
from modules.identity import Permission, Principal, ResourceMeta, audited_route, move_to_folder
from modules.identity.deps import require
from modules.library import service
from modules.library.models import LibraryFile

router = APIRouter(prefix="/library", tags=["library"], route_class=audited_route(LibraryFile))
view = require(Permission.LIBRARY_VIEW)
manage = require(Permission.LIBRARY_MANAGE)


def _data_dir(request: Request) -> Path:
    return Path(get_container(request).settings.data_dir)


@router.get("/files")
async def list_files(
    q: str = "",
    scope: Literal["mine", "shared", "all"] = "mine",
    source: str | None = None,
    folder_id: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    sort: Literal["new", "old", "name", "name_desc", "size"] = "new",
    limit: int = 50,
    offset: int = 0,
    me: Principal = Depends(view),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    limit, offset = page_params(limit, offset, 200)
    rows, total = await service.search(
        s,
        me,
        q=q[:100],
        scope=scope,
        source=source,
        folder_id=folder_id,
        date_from=date_from,
        date_to=date_to,
        sort=sort,
        limit=limit,
        offset=offset,
    )
    counts = await service.folder_counts(s, me, scope)
    return {
        "items": [service.to_dict(r, me) for r in rows],
        "total": total,
        "folder_counts": counts,
    }


@router.get("/files/{file_id}")
async def get_file(
    file_id: str, me: Principal = Depends(view), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return service.to_dict(await service.get(s, me, file_id), me)


async def _path(
    request: Request, s: AsyncSession, me: Principal, file_id: str
) -> tuple[LibraryFile, Path]:
    row = await service.get(s, me, file_id)
    path = service.stored_path(_data_dir(request), row.id)
    if not path.is_file():
        raise NotFound("plik biblioteki", file_id)
    return row, path


@router.get("/files/{file_id}/download")
async def download(
    file_id: str,
    request: Request,
    me: Principal = Depends(view),
    s: AsyncSession = Depends(db_session),
) -> FileResponse:
    row, path = await _path(request, s, me, file_id)
    # zawsze jako załącznik: przeglądarka nie wykona pliku HTML/SVG z wyniku agenta
    return FileResponse(
        path,
        filename=row.name,
        media_type=row.media_type,
        content_disposition_type="attachment",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.get("/files/{file_id}/preview")
async def preview(
    file_id: str,
    request: Request,
    me: Principal = Depends(view),
    s: AsyncSession = Depends(db_session),
) -> FileResponse:
    """Obraz do wstawienia jako ``<img>``; CSP odcina skrypty także przy otwarciu adresu bezpośrednio."""
    row, path = await _path(request, s, me, file_id)
    media = service.IMAGE_TYPES.get(Path(row.name).suffix.lower())
    if media is None:
        raise NotFound("obraz", file_id)
    return FileResponse(
        path,
        media_type=media,
        headers={
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": "inline",
        },
    )


@router.get("/files/{file_id}/text")
async def text_preview(
    file_id: str,
    request: Request,
    me: Principal = Depends(view),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Początek pliku tekstowego (do 200 kB) jako zwykły tekst do podglądu."""
    row, path = await _path(request, s, me, file_id)
    if not service.is_text(row.name):
        raise NotFound("podgląd tekstowy", file_id)
    text, cut = service.read_text(path)
    return {"text": text, "truncated": cut}


@router.patch("/files/{file_id}")
async def update_file(
    file_id: str,
    body: ResourceMeta,
    me: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Przeniesienie do folderu (także do katalogu głównego) i widoczność."""
    row = await service.get_own(s, me, file_id)
    await move_to_folder(s, me, row, body)
    await s.commit()
    return service.to_dict(row, me)


@router.delete("/files/{file_id}", status_code=204)
async def delete_file(
    file_id: str,
    request: Request,
    me: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> None:
    await service.delete_file(s, me, _data_dir(request), file_id)
    await s.commit()
