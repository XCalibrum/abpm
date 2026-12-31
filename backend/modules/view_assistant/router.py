# SPDX-License-Identifier: LicenseRef-ABPM
"""API czatu na ekranie. Wszystko wymaga ``agent.run``, a rozmowa i działania należą tylko do tej osoby."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError
from app.deps import db_session, get_container
from modules import chat, runtime
from modules.identity import Permission, Principal
from modules.identity.deps import require
from modules.view_assistant import elements, service, system
from modules.view_assistant.models import ViewAction
from modules.view_assistant.screen import Screen

router = APIRouter(prefix="/view-assistant", tags=["view_assistant"])
run_perm = require(Permission.AGENT_RUN)

TAB = Field(min_length=8, max_length=40)


class ConversationIn(BaseModel):
    agent_id: str = Field(min_length=1, max_length=36)
    fresh: bool = False


class MessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=100_000)
    tab: str = TAB
    screen: Screen


class ResultIn(BaseModel):
    tab: str = TAB
    ok: bool
    message: str = Field(default="", max_length=500)
    screen: Screen | None = None


@router.get("/agents")
async def list_agents(
    q: str = Query(default="", max_length=100),
    ids: str = Query(default="", max_length=8000),
    limit: int = Query(default=20, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Agenci do okna wyboru: dostępni tej osobie i z „Obsługą ekranu”."""
    return await service.agent_page(s, p, q=q, ids=ids, limit=limit, offset=offset)


@router.post("/conversations")
async def open_conversation(
    body: ConversationIn,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    conv = await service.open_conversation(s, p, body.agent_id, fresh=body.fresh)
    await s.commit()
    return await chat.detail(s, conv)


@router.post("/conversations/{conv_id}/messages", status_code=201)
async def send_message(
    conv_id: str,
    body: MessageIn,
    request: Request,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    conv = await service.own_conversation(s, p, conv_id)
    run = await service.send(
        s, get_container(request).runs, p, conv, body.text, body.tab, body.screen
    )
    return runtime.to_dict(run)


@router.get("/conversations/{conv_id}/actions")
async def list_actions(
    conv_id: str,
    tab: str = Query(min_length=8, max_length=40),
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    conv = await service.own_conversation(s, p, conv_id)
    return await service.actions(s, p, conv, tab)


@router.post("/actions/{action_id}/result", status_code=204)
async def report_result(
    action_id: str,
    body: ResultIn,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
) -> None:
    await service.report(
        s, p, action_id, body.tab, ok=body.ok, message=body.message, screen=body.screen
    )
    await s.commit()


class ConfirmIn(BaseModel):
    accept: bool


@router.post("/actions/{action_id}/confirm")
async def confirm_action(
    action_id: str,
    body: ConfirmIn,
    request: Request,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Przyciski „Usuń” albo „Zapisz” i „Anuluj” przy działaniu, które czeka na człowieka."""
    out = await service.confirm(s, p, action_id, accept=body.accept)
    await s.commit()
    if body.accept and out["op"] == "call":
        # po zapisaniu odpowiedzi człowieka: żądanie ma własną sesję i nie może czekać na naszą transakcję
        row = await s.get(ViewAction, action_id)
        assert row is not None
        call = row.payload
        await s.commit()
        answer = await system.perform(
            request.app, p.user_id, call["method"], call["path"], call["query"], call["body"]
        )
        message = "" if answer["ok"] else system.error_message(answer)[:500]
        out = await service.called(s, action_id, answer["status"], message)
        await s.commit()
    if body.accept and out["op"] == "element":
        row = await s.get(ViewAction, action_id)
        assert row is not None
        wanted, message_id = row.payload, row.message_id
        kind = elements.KINDS[wanted["path"]]
        await s.commit()
        done: list[dict[str, str]] = []
        try:
            if wanted["action"] == elements.DELETE:
                # od pytania do kliknięcia coś mogło zacząć używać tego elementu
                await elements.ensure_unused(s, request.app, p.user_id, kind, wanted["items"])
            await s.commit()
            done, problem = await elements.perform(
                request.app,
                p.user_id,
                kind,
                wanted["action"],
                wanted["items"],
                wanted["folder_id"],
            )
        except DomainError as exc:
            problem = exc.message[:500]
        out = await service.element_done(s, action_id, message_id, done, problem)
        await s.commit()
    return out


class FailedIn(BaseModel):
    message: str = Field(min_length=1, max_length=500)


@router.post("/actions/{action_id}/failed")
async def save_failed(
    action_id: str,
    body: FailedIn,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Zatwierdzony zapis się nie udał: powód zostaje w panelu."""
    out = await service.save_failed(s, p, action_id, body.message)
    await s.commit()
    return out


@router.post("/actions/{action_id}/undo")
async def undo_change(
    action_id: str,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    out = await service.undo(s, p, action_id)
    await s.commit()
    return out
