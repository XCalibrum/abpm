# SPDX-License-Identifier: LicenseRef-ABPM
"""API indeksu źródeł wiedzy: pozycje (linki), sprawdzanie, dokumenty i próbne wyszukiwanie."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import db_session, get_container, page_params
from modules import agents, identity
from modules.identity import Permission, Principal
from modules.identity.deps import current_user, require
from modules.sources import classify
from modules.sources.files_router import router as files_router
from modules.sources.index import Viewer
from modules.sources.models import SourceChunk, SourceDocument
from modules.sources.relations_router import router as relations_router
from modules.sources.service import (
    URL_KINDS,
    SourceIndex,
    as_source,
    is_system,
    item_out,
    location,
)

router = APIRouter(tags=["sources"])
router.include_router(files_router)
router.include_router(relations_router)
manage = require(Permission.SKILL_MANAGE)


class ItemsIn(BaseModel):
    refs: list[str] = Field(min_length=1, max_length=100)
    include_children: bool = False
    #: ref → refy nadrzędnych w drzewie (wybór z drzewa źródła)
    trails: dict[str, list[str]] = Field(default_factory=dict, max_length=100)


class CheckIn(BaseModel):
    #: puste = wszystkie pozycje
    item_ids: list[str] = Field(default_factory=list, max_length=500)


class RecipeIn(BaseModel):
    link: str = Field(min_length=1, max_length=2000)


class CategoriesIn(BaseModel):
    #: puste = cały dokument
    section_id: str | None = None
    categories: dict[str, str | list[str]] = Field(max_length=8)


class SearchIn(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    limit: int = Field(default=8, ge=1, le=20)
    filters: dict[str, str] = Field(default_factory=dict, max_length=8)


def _sources(request: Request) -> SourceIndex:
    return get_container(request).sources


async def _viewer(request: Request, s: AsyncSession, p: Principal) -> Viewer:
    return await get_container(request).knowledge_tools.viewer_for(s, p.user_id)


async def _overview(
    sources: SourceIndex, s: AsyncSession, knowledge: agents.LibraryKnowledge
) -> dict[str, Any]:
    items = await sources.list_items(s, knowledge)
    await s.commit()

    async def count(model: Any, *where: Any) -> int:
        stmt = select(func.count()).select_from(model).where(model.knowledge_id == knowledge.id)
        return int(await s.scalar(stmt.where(*where)) or 0)

    return {
        "supported": sources.supports(knowledge.kind),
        "accepts_links": knowledge.kind in URL_KINDS and sources.supports(knowledge.kind),
        "browsable": sources.browsable(knowledge),
        "hierarchical": is_system(knowledge),
        "automatic": sources.automatic(knowledge),
        "items": items,
        "documents": await s.scalar(
            select(func.count(SourceDocument.external_id.distinct())).where(
                SourceDocument.knowledge_id == knowledge.id
            )
        ),
        "chunks": await count(SourceChunk),
        "vectors": await count(SourceChunk, SourceChunk.vector.is_not(None)),
        "embedding_error": sources.last_embed_error,
        #: dokumenty czekające na kategorie wg obecnej definicji
        "unclassified": len(
            await sources.unclassified(
                s, knowledge.id, (knowledge.config or {}).get("categories") or []
            )
        ),
    }


@router.get("/knowledge/{knowledge_id}/index")
async def overview(
    knowledge_id: str,
    request: Request,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    knowledge = await agents.knowledge_for(s, p, knowledge_id)
    return await _overview(_sources(request), s, knowledge)


@router.get("/knowledge/{knowledge_id}/browse")
async def browse(
    knowledge_id: str,
    request: Request,
    ref: str = "",
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    knowledge = await agents.knowledge_for(s, p, knowledge_id, edit=True)
    return {"items": await _sources(request).browse(s, knowledge, ref[:2000])}


@router.post("/knowledge/{knowledge_id}/items", status_code=201)
async def add_items(
    knowledge_id: str,
    body: ItemsIn,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    knowledge = await agents.knowledge_for(s, p, knowledge_id, edit=True)
    rows = await _sources(request).add_items(
        s, p, knowledge, body.refs, body.include_children, body.trails
    )
    await s.commit()
    return {"items": [item_out(r) for r in rows]}


@router.delete("/knowledge/{knowledge_id}/items/{item_id}", status_code=204)
async def remove_item(
    knowledge_id: str,
    item_id: str,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> None:
    await agents.knowledge_for(s, p, knowledge_id, edit=True)
    await _sources(request).remove_item(s, p, knowledge_id, item_id)
    await s.commit()


@router.post("/knowledge/{knowledge_id}/items/{item_id}/check")
async def check_item(
    knowledge_id: str,
    item_id: str,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    await agents.knowledge_for(s, p, knowledge_id, edit=True)
    sources = _sources(request)
    await sources.get_item(s, knowledge_id, item_id)
    await s.commit()
    await sources.sync_item(item_id, force=True)
    await sources.refresh_vectors()
    s.expire_all()  # po expire odczyt pól starego obiektu wywołałby błąd, stąd id z adresu
    return await _overview(sources, s, await agents.knowledge_for(s, p, knowledge_id))


@router.post("/knowledge/{knowledge_id}/check")
async def check_all(
    knowledge_id: str,
    request: Request,
    body: CheckIn | None = None,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    knowledge = await agents.knowledge_for(s, p, knowledge_id, edit=True)
    sources = _sources(request)
    items = await sources.list_items(s, knowledge)
    await s.commit()
    wanted = set(body.item_ids) if body else set()
    for item in items:
        if not wanted or item["id"] in wanted:
            await sources.sync_item(item["id"], force=True)
    await sources.refresh_vectors()
    s.expire_all()
    return await _overview(sources, s, await agents.knowledge_for(s, p, knowledge_id))


@router.get("/knowledge/{knowledge_id}/documents")
async def documents(
    knowledge_id: str,
    request: Request,
    q: str = "",
    limit: int = 50,
    offset: int = 0,
    category: str = "",
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    knowledge = await agents.knowledge_for(s, p, knowledge_id)
    limit, offset = page_params(limit, offset)
    items, total, facets = await _sources(request).documents(
        s, knowledge, await _viewer(request, s, p), q, limit, offset, category[:120]
    )
    return {"items": items, "total": total, "categories": facets}


@router.get("/knowledge/{knowledge_id}/documents/{document_id}")
async def document(
    knowledge_id: str,
    document_id: str,
    request: Request,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    await agents.knowledge_for(s, p, knowledge_id)
    row, sections = await _sources(request).document(
        s, [knowledge_id], document_id, await _viewer(request, s, p)
    )
    return {
        "id": row.id,
        "title": row.title,
        "url": row.url,
        "location": location(row),
        "updated_at": row.remote_updated_at,
        "attributes": row.attributes,
        "categories": classify.public(row.categories),
        "audience": row.audience,
        "sections": [
            {
                "id": x.id,
                "ordinal": x.ordinal,
                "heading_path": x.heading_path,
                "text": x.text,
                "categories": x.categories,
                "manual": x.manual,
            }
            for x in sections
        ],
    }


@router.post("/knowledge/{knowledge_id}/search")
async def search(
    knowledge_id: str,
    body: SearchIn,
    request: Request,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    await agents.knowledge_for(s, p, knowledge_id)
    hits = await _sources(request).search(
        s,
        [knowledge_id],
        [body.query],
        viewer=await _viewer(request, s, p),
        limit=body.limit,
        filters=body.filters,
    )
    return {"items": hits}


@router.post("/knowledge/{knowledge_id}/recipe")
async def recipe(
    knowledge_id: str,
    body: RecipeIn,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Agent systemowy układa przepis na pobieranie przez MCP i pokazuje próbkę."""
    source = as_source(await agents.knowledge_for(s, p, knowledge_id, edit=True))
    await s.commit()
    return await _sources(request).prepare_recipe(source, body.link.strip())


@router.put("/knowledge/{knowledge_id}/documents/{document_id}/categories")
async def set_categories(
    knowledge_id: str,
    document_id: str,
    body: CategoriesIn,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    await agents.knowledge_for(s, p, knowledge_id, edit=True)
    sources = _sources(request)
    row, _ = await sources.document(s, [knowledge_id], document_id, await _viewer(request, s, p))
    await sources.set_categories(s, p, row, body.section_id, body.categories)
    await s.commit()
    return {"ok": True}


@router.get("/knowledge-options")
async def options(
    _: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Do formularza źródła: role, którym można zawęzić treść."""
    return {"roles": [r.key for r in await identity.roles.list_roles(s)]}


@router.get("/knowledge-options/users")
async def option_users(
    q: str = "",
    ids: str = "",
    limit: int = 20,
    offset: int = 0,
    _: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Strona użytkowników do okna wyboru odbiorców. ``ids=a,b`` rozwiązuje nazwy wybranych."""
    limit, offset = page_params(limit, offset)
    stmt = select(identity.User)
    if needle := q.strip().lower()[:100]:
        stmt = stmt.where(
            or_(
                func.lower(identity.User.username).contains(needle, autoescape=True),
                func.lower(identity.User.display_name).contains(needle, autoescape=True),
            )
        )
    if wanted := [i for i in ids.split(",") if i]:
        stmt = stmt.where(identity.User.id.in_(wanted[:200]))
    total = await s.scalar(select(func.count()).select_from(stmt.subquery()))
    users = await s.scalars(stmt.order_by(identity.User.username).limit(limit).offset(offset))
    return {
        "items": [{"id": u.id, "name": u.display_name or u.username} for u in users],
        "total": int(total or 0),
    }
