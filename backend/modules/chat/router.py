# SPDX-License-Identifier: LicenseRef-ABPM
"""API rozmów z agentem: lista, rozmowa z wiadomościami, wysyłanie, załączniki."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError
from app.deps import db_session, get_container
from modules.chat import service, task_assistant
from modules.identity import Permission, Principal
from modules.identity.deps import current_user, require
from modules.runtime import to_dict

router = APIRouter(tags=["chat"])
run_perm = require(Permission.AGENT_RUN)


class ConversationIn(BaseModel):
    title: str | None = Field(default=None, max_length=200)


class ConversationPatch(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    favorite: bool | None = None
    #: cała lista tagów rozmowy (zastępuje dotychczasowe)
    tags: list[str] | None = Field(default=None, max_length=50)


class RecordRef(BaseModel):
    object_id: str = Field(min_length=1, max_length=36)
    record_id: str = Field(min_length=1, max_length=36)


class MessageIn(BaseModel):
    text: str = Field(default="", max_length=100_000)
    attachment_ids: list[str] = Field(default_factory=list, max_length=50)
    #: rekordy obiektów dołączone do kontekstu rozmowy
    records: list[RecordRef] = Field(default_factory=list, max_length=20)


@router.get("/agents/{agent_id}/conversations")
async def list_conversations(
    agent_id: str,
    limit: int | None = Query(default=None, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    favorite: bool | None = None,
    q: str = Query(default="", max_length=100),
    tag: list[str] | None = Query(default=None, max_length=50),
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Rozmowy tej osoby z agentem. Bez ``limit`` wszystkie, z ``limit`` strona. ``favorite``, ``q`` i ``tag``
    (powtarzalny, wystarczy jeden z podanych) zawężają."""
    rows, total = await service.list_for_agent(
        s,
        agent_id,
        owner_id=p.user_id,
        limit=limit,
        offset=offset,
        favorite=favorite,
        query=q,
        tags=tag,
    )
    tags = await service.tags_of(s, [c.id for c in rows])
    return {"items": [service.to_dict_conv(c, tags[c.id]) for c in rows], "total": total}


@router.get("/conversation-tags")
async def list_tags(
    agent_id: str | None = Query(default=None, max_length=36),
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Tagi rozmów tej osoby z liczbą rozmów (z ``agent_id`` tylko rozmowy z tym agentem)."""
    return {"items": await service.user_tags(s, p.user_id, agent_id)}


@router.post("/agents/{agent_id}/conversations", status_code=201)
async def create_conversation(
    agent_id: str,
    body: ConversationIn,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    conv = await service.create(s, p, agent_id, body.title)
    await s.commit()
    return await service.detail(s, conv)


class TaskChatIn(BaseModel):
    #: None = ostatnio wybrany agent albo asystent z kroku procesu
    agent_id: str | None = Field(default=None, max_length=36)


@router.get("/tasks/{task_id}/assistant")
async def task_assistant_overview(
    task_id: str,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Agent wybrany do pomocy przy zadaniu i liczba agentów do wyboru."""
    p.require(Permission.TASK_WORK)
    return await task_assistant.overview(s, p, task_id)


@router.get("/tasks/{task_id}/assistant/agents")
async def task_assistant_agents(
    task_id: str,
    q: str = Query(default="", max_length=100),
    ids: str = Query(default="", max_length=8000),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Agenci do okna wyboru przy zadaniu."""
    p.require(Permission.TASK_WORK)
    return await task_assistant.agent_page(s, p, task_id, q=q, ids=ids, limit=limit, offset=offset)


@router.post("/tasks/{task_id}/conversation")
async def task_conversation(
    task_id: str,
    body: TaskChatIn | None = None,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Rozmowa z asystentem zadania manualnego (zakładana przy pierwszym otwarciu)."""
    p.require(Permission.TASK_WORK)
    conv = await task_assistant.open_conversation(s, p, task_id, body.agent_id if body else None)
    await s.commit()
    return await service.detail(s, conv)


@router.get("/conversations/{conv_id}")
async def get_conversation(
    conv_id: str, p: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return await service.detail(s, await service.get_own(s, p, conv_id))


@router.get("/conversations/{conv_id}/history")
async def conversation_history(
    conv_id: str,
    q: str = Query(default="", max_length=100),
    limit: int = Query(default=20, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Poprzednie rozmowy przy tym samym elemencie co ta (okno historii w panelu agenta)."""
    conv = await service.get_own(s, p, conv_id)
    return await service.history(s, conv, query=q, limit=limit, offset=offset)


@router.patch("/conversations/{conv_id}")
async def update_conversation(
    conv_id: str,
    body: ConversationPatch,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    conv = await service.update(s, await service.get_own(s, p, conv_id), body.title, body.favorite)
    if body.tags is not None:
        tags = await service.set_tags(s, conv, body.tags)
    else:
        tags = (await service.tags_of(s, [conv.id]))[conv.id]
    await s.commit()
    return service.to_dict_conv(conv, tags)


@router.post("/conversations/{conv_id}/messages", status_code=201)
async def send_message(
    conv_id: str,
    body: MessageIn,
    request: Request,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    conv = await service.get_own(s, p, conv_id)
    if body.records:
        # treść rekordu widzi tylko ten, kto widzi dane obiektów
        p.require(Permission.RECORD_VIEW)
    run = await service.send(
        s,
        get_container(request).runs,
        p,
        conv,
        body.text,
        body.attachment_ids,
        [(r.object_id, r.record_id) for r in body.records],
    )
    return to_dict(run)


@router.post("/conversations/{conv_id}/attachments", status_code=201)
async def upload_attachment(
    conv_id: str,
    file: UploadFile,
    request: Request,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    conv = await service.get_own(s, p, conv_id)
    data = await file.read(service.MAX_ATTACHMENT_BYTES + 1)
    if not file.filename:
        raise DomainError("chat.attachment_name", "Plik nie ma nazwy.", status_code=422)
    att = await service.add_attachment(
        s,
        get_container(request).runs,
        conv,
        file.filename,
        file.content_type or "application/octet-stream",
        data,
    )
    await s.commit()
    return service.attachment_dict(att)


@router.post("/conversations/{conv_id}/export-attachments", status_code=201)
async def export_attachments(
    conv_id: str,
    request: Request,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Załączniki rozmowy zapisane w magazynie plików: start procesu z rozmowy podaje ich id."""
    conv = await service.get_own(s, p, conv_id)
    items = await service.export_attachments(s, p, get_container(request).runs, conv)
    await s.commit()
    return {"items": items}


@router.delete("/conversations/{conv_id}/attachments/{att_id}", status_code=204)
async def delete_attachment(
    conv_id: str,
    att_id: str,
    request: Request,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
) -> None:
    conv = await service.get_own(s, p, conv_id)
    await service.remove_attachment(s, get_container(request).runs, conv, att_id)
    await s.commit()


@router.delete("/conversations/{conv_id}", status_code=204)
async def delete_conversation(
    conv_id: str,
    request: Request,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
) -> None:
    conv = await service.get_own(s, p, conv_id)
    await service.delete(s, get_container(request).runs, p, conv)
    await s.commit()
