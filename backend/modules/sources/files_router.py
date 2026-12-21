# SPDX-License-Identifier: LicenseRef-ABPM
"""API plików źródła wiedzy: lista, wgranie wielu plików, podgląd, pobranie, wersje, podmiana i usunięcie."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError, NotFound
from app.deps import db_session, get_container, page_params
from modules import agents
from modules.files import INLINE_TYPES
from modules.identity import Permission, Principal
from modules.identity.deps import current_user, require
from modules.sources import index, uploads
from modules.sources.extract import GROUPS

router = APIRouter(tags=["sources"])
manage = require(Permission.SKILL_MANAGE)
#: plików w jednym wgraniu
MAX_BATCH = 50


class FileMetaIn(BaseModel):
    name: str | None = Field(default=None, max_length=300)
    description: str | None = Field(default=None, max_length=5000)


async def _visible(
    request: Request, s: AsyncSession, p: Principal, knowledge_id: str
) -> agents.LibraryKnowledge:
    """Źródło, którego treść ta osoba może czytać (widoczność i zawężeni odbiorcy)."""
    knowledge = await agents.knowledge_for(s, p, knowledge_id)
    viewer = await get_container(request).knowledge_tools.viewer_for(s, p.user_id)
    audience = dict((knowledge.config or {}).get("audience") or {})
    if not index.allowed(audience, viewer, knowledge.owner_id):
        raise NotFound("źródło wiedzy", knowledge_id)
    return knowledge


async def _reindex(request: Request, item_id: str | None) -> None:
    if item_id:
        await get_container(request).sources.sync_item(item_id, force=True)


async def _read(upload: UploadFile, limit_mb: int) -> bytes:
    return await upload.read(limit_mb * 1024 * 1024 + 1)


@router.get("/knowledge/{knowledge_id}/files")
async def list_files(
    knowledge_id: str,
    request: Request,
    q: str = "",
    limit: int = 25,
    offset: int = 0,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    knowledge = await _visible(request, s, p, knowledge_id)
    limit, offset = page_params(limit, offset)
    rows, total = await uploads.page(s, knowledge.id, q, limit, offset)
    return {
        "items": [uploads.file_out(r) for r in rows],
        "total": total,
        "limits": {**uploads.limits(knowledge.config or {}), "groups": list(GROUPS)},
    }


@router.post("/knowledge/{knowledge_id}/files", status_code=201)
async def upload_files(
    knowledge_id: str,
    request: Request,
    files: list[UploadFile],
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Każdy plik osobno: błąd jednego nie zatrzymuje pozostałych."""
    knowledge = await agents.knowledge_for(s, p, knowledge_id, edit=True)
    limit_mb = uploads.limits(knowledge.config or {})["max_file_mb"]
    added: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for upload in files[:MAX_BATCH]:
        name = upload.filename or "plik"
        try:
            # plik jest sprawdzany przed zapisem, więc odrzucony niczego nie zostawia w sesji
            row = await uploads.add(s, p, knowledge, name, await _read(upload, limit_mb))
            added.append(uploads.file_out(row))
        except DomainError as exc:
            detail = exc.issues[0].message if getattr(exc, "issues", None) else exc.message
            errors.append({"name": name, "message": detail})
    if len(files) > MAX_BATCH:
        errors.append(
            {
                "name": "",
                "message": f"Jednorazowo można wgrać {MAX_BATCH} plików. Resztę dodaj osobno.",
            }
        )
    item_id = await uploads.mark_changed(s, knowledge.id) if added else None
    await s.commit()
    await _reindex(request, item_id)
    return {"items": added, "errors": errors}


@router.get("/knowledge/{knowledge_id}/files/{file_id}")
async def file_detail(
    knowledge_id: str,
    file_id: str,
    request: Request,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    knowledge = await _visible(request, s, p, knowledge_id)
    row = await uploads.get(s, knowledge.id, file_id)
    text = row.text
    return {
        **uploads.file_out(row),
        "knowledge_title": knowledge.title,
        "text": text[: uploads.PREVIEW_CHARS],
        "text_truncated": len(text) > uploads.PREVIEW_CHARS,
        "versions": [
            uploads.version_out(v, row.version_id) for v in await uploads.versions(s, row.id)
        ],
    }


@router.get("/knowledge/{knowledge_id}/files/{file_id}/content")
async def file_content(
    knowledge_id: str,
    file_id: str,
    request: Request,
    version: str = "",
    download: bool = False,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> Response:
    knowledge = await _visible(request, s, p, knowledge_id)
    row = await uploads.get(s, knowledge.id, file_id)
    v = await uploads.content(s, row, version or None)
    inline = v.content_type in INLINE_TYPES and not download
    pdf = v.content_type == "application/pdf"
    return Response(
        content=v.data,
        media_type=v.content_type,
        headers={
            "Content-Disposition": f"{'inline' if inline else 'attachment'}; filename*=UTF-8''{quote(v.name)}",
            "X-Content-Type-Options": "nosniff",
            # podgląd w ramce aplikacji (ten sam adres). PDF bez „sandbox”, bo przeglądarka nie pokaże go w
            # piaskownicy: typ jest sprawdzony po zawartości, a nosniff nie pozwoli potraktować go jak strony
            "X-Frame-Options": "SAMEORIGIN",
            "Content-Security-Policy": (
                "frame-ancestors 'self'"
                if pdf
                else "sandbox; default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; "
                "frame-ancestors 'self'"
            ),
            "Cache-Control": "private, no-cache",
        },
    )


@router.patch("/knowledge/{knowledge_id}/files/{file_id}")
async def update_file(
    knowledge_id: str,
    file_id: str,
    body: FileMetaIn,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    knowledge = await agents.knowledge_for(s, p, knowledge_id, edit=True)
    row = await uploads.update(
        s, p, knowledge, file_id, name=body.name, description=body.description
    )
    out = uploads.file_out(row)
    item_id = await uploads.mark_changed(s, knowledge.id)
    await s.commit()
    await _reindex(request, item_id)
    return out


@router.put("/knowledge/{knowledge_id}/files/{file_id}/content")
async def replace_file(
    knowledge_id: str,
    file_id: str,
    request: Request,
    file: UploadFile,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    knowledge = await agents.knowledge_for(s, p, knowledge_id, edit=True)
    limit_mb = uploads.limits(knowledge.config or {})["max_file_mb"]
    row = await uploads.replace(
        s, p, knowledge, file_id, file.filename or "plik", await _read(file, limit_mb)
    )
    out = uploads.file_out(row)
    item_id = await uploads.mark_changed(s, knowledge.id)
    await s.commit()
    await _reindex(request, item_id)
    return out


@router.post("/knowledge/{knowledge_id}/files/{file_id}/versions/{version_id}/restore")
async def restore_version(
    knowledge_id: str,
    file_id: str,
    version_id: str,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    knowledge = await agents.knowledge_for(s, p, knowledge_id, edit=True)
    row = await uploads.restore(s, p, knowledge, file_id, version_id)
    out = uploads.file_out(row)
    item_id = await uploads.mark_changed(s, knowledge.id)
    await s.commit()
    await _reindex(request, item_id)
    return out


@router.delete("/knowledge/{knowledge_id}/files/{file_id}", status_code=204)
async def delete_file(
    knowledge_id: str,
    file_id: str,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> None:
    knowledge = await agents.knowledge_for(s, p, knowledge_id, edit=True)
    await uploads.remove(s, p, knowledge, file_id)
    item_id = await uploads.mark_changed(s, knowledge.id)
    await s.commit()
    await _reindex(request, item_id)
