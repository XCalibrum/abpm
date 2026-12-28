# SPDX-License-Identifier: LicenseRef-ABPM
"""API powiązań wiedzy: lista przy źródle, dodanie, zmiana, usunięcie i szukanie we wszystkich źródłach.

Czytać może każdy, kto widzi źródło (i dokument, do którego przypięto powiązanie). Dodaje osoba, która pracuje
(może uruchamiać agentów), zmienia i usuwa autor albo ten, kto może edytować źródło.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from app.deps import db_session, get_container, page_params
from modules import agents
from modules.identity import Permission, Principal
from modules.identity.deps import current_user, require
from modules.sources import index, relations

router = APIRouter(tags=["sources"])
write = require(Permission.AGENT_RUN)


class RelationIn(BaseModel):
    kind: str = Field(max_length=20)
    value: str = Field(max_length=4000)
    title: str = Field(default="", max_length=1000)
    note: str = Field(default="", max_length=20000)
    #: dokument źródła, puste = całe źródło
    document_id: str | None = Field(default=None, max_length=36)


class RelationEdit(RelationIn):
    #: udostępnij wszystkim z dostępem (zdejmuje ograniczenie nałożone na wpis agenta)
    release: bool = False


async def _source(
    request: Request, s: AsyncSession, p: Principal, knowledge_id: str
) -> tuple[index.Scope, index.Viewer]:
    knowledge = await agents.knowledge_for(s, p, knowledge_id)
    viewer = await get_container(request).knowledge_tools.viewer_for(s, p.user_id)
    return relations.scope_of(knowledge), viewer


async def _document_ref(
    request: Request,
    s: AsyncSession,
    knowledge_id: str,
    document_id: str | None,
    viewer: index.Viewer,
) -> str:
    """Identyfikator u źródła dokumentu, który pytający widzi."""
    if not document_id:
        return ""
    row, _ = await get_container(request).sources.document(s, [knowledge_id], document_id, viewer)
    return row.external_id


async def _out(s: AsyncSession, p: Principal, found: list[relations.Found]) -> list[dict[str, Any]]:
    people = await relations.names(s, found)
    return [
        {
            **relations.to_dict(f, people),
            "can_change": relations.can_change(p, f),
            "can_release": relations.can_release(p, f),
        }
        for f in found
    ]


@router.get("/knowledge/{knowledge_id}/relations")
async def list_relations(
    knowledge_id: str,
    request: Request,
    q: str = "",
    kind: str = "",
    document_id: str = "",
    limit: int = 25,
    offset: int = 0,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    scope, viewer = await _source(request, s, p, knowledge_id)
    limit, offset = page_params(limit, offset)
    ref = (
        await _document_ref(request, s, knowledge_id, document_id, viewer) if document_id else None
    )
    found, total = await get_container(request).sources.find_relations(
        s,
        [scope],
        viewer,
        query=q[:500],
        kind=kind[:20],
        document_ref=ref,
        limit=limit,
        offset=offset,
        hidden=True,
    )
    return {"items": await _out(s, p, found), "total": total}


@router.get("/knowledge/{knowledge_id}/relations/{relation_id}")
async def read_relation(
    knowledge_id: str,
    relation_id: str,
    request: Request,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    scope, viewer = await _source(request, s, p, knowledge_id)
    return (await _out(s, p, [await relations.get(s, scope, viewer, relation_id, hidden=True)]))[0]


@router.post("/knowledge/{knowledge_id}/relations", status_code=201)
async def add_relation(
    knowledge_id: str,
    body: RelationIn,
    request: Request,
    p: Principal = Depends(write),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    scope, viewer = await _source(request, s, p, knowledge_id)
    # źródło o zawężonych odbiorcach: spoza nich nie da się nic do niego dopisać
    if not body.document_id and not relations.may_attach(scope, viewer):
        raise NotFound("źródło wiedzy", knowledge_id)
    ref = await _document_ref(request, s, knowledge_id, body.document_id, viewer)
    row, _ = await relations.add(
        s,
        scope,
        viewer,
        document_ref=ref,
        kind=body.kind,
        value=body.value,
        title=body.title,
        note=body.note,
    )
    await s.commit()
    await get_container(request).sources.embed_relations(ids=[row.id])
    return (await _out(s, p, [await relations.get(s, scope, viewer, row.id)]))[0]


@router.put("/knowledge/{knowledge_id}/relations/{relation_id}")
async def update_relation(
    knowledge_id: str,
    relation_id: str,
    body: RelationEdit,
    request: Request,
    p: Principal = Depends(write),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    scope, viewer = await _source(request, s, p, knowledge_id)
    found = await relations.get(s, scope, viewer, relation_id)
    if body.document_id:
        ref = await _document_ref(request, s, knowledge_id, body.document_id, viewer)
    else:
        # dokument zniknął z indeksu: brak wyboru nie może przenieść wpisu na całe źródło
        ref = found.row.document_ref if found.row.document_ref and found.document is None else ""
    await relations.update(
        s,
        p,
        viewer,
        found,
        document_ref=ref,
        kind=body.kind,
        value=body.value,
        title=body.title,
        note=body.note,
        release=body.release,
    )
    await s.commit()
    await get_container(request).sources.embed_relations(ids=[relation_id])
    return (await _out(s, p, [await relations.get(s, scope, viewer, relation_id)]))[0]


@router.delete("/knowledge/{knowledge_id}/relations/{relation_id}", status_code=204)
async def delete_relation(
    knowledge_id: str,
    relation_id: str,
    request: Request,
    p: Principal = Depends(write),
    s: AsyncSession = Depends(db_session),
) -> None:
    scope, viewer = await _source(request, s, p, knowledge_id)
    found = await relations.get(s, scope, viewer, relation_id, hidden=True)
    await relations.remove(s, p, found)
    await s.commit()


@router.get("/knowledge-elements")
async def list_elements(
    kind: str,
    q: str = "",
    object_id: str = "",
    limit: int = 20,
    offset: int = 0,
    p: Principal = Depends(write),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Elementy XBPM do powiązania, tylko te, które pytający widzi. Rekordy wybiera się z jednego obiektu
    (``object_id``), a obiekty oddaje ``kind=object``."""
    limit, offset = page_params(limit, offset)
    if not relations.ELEMENTS or kind not in ("object", *relations.ELEMENT_KINDS):
        return {"items": [], "total": 0}
    items, total = await relations.ELEMENTS[0].page(s, p, kind, q[:200], object_id, limit, offset)
    return {"items": items, "total": total}


@router.get("/knowledge-work/{run_id}")
async def read_work(
    run_id: str,
    request: Request,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Wiedza przy wyniku przebiegu: przeczytane dokumenty i powiązania, które pytający widzi."""
    viewer = await get_container(request).knowledge_tools.viewer_for(s, p.user_id)
    documents, found = await relations.of_work(s, p, viewer, run_id)
    return {"documents": documents, "relations": await _out(s, p, found)}


@router.get("/knowledge-relations")
async def search_relations(
    request: Request,
    q: str = "",
    kind: str = "",
    limit: int = 25,
    offset: int = 0,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Od elementu do wiedzy: szukanie we wszystkich źródłach, które pytający widzi."""
    limit, offset = page_params(limit, offset)
    c = get_container(request)
    scopes = await relations.visible_sources(s, p)
    viewer = await c.knowledge_tools.viewer_for(s, p.user_id)
    found, total = await c.sources.find_relations(
        s, scopes, viewer, query=q[:500], kind=kind[:20], limit=limit, offset=offset, hidden=True
    )
    return {"items": await _out(s, p, found), "total": total}
