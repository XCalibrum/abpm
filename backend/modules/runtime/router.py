# SPDX-License-Identifier: LicenseRef-ABPM
"""API uruchomień: start, stan, zdarzenia na żywo (SSE), przerwanie."""

from __future__ import annotations

import base64
import json
from collections.abc import AsyncIterator
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import ColumnElement, and_, column, func, or_, select, table
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.core.errors import Conflict, DomainError, Forbidden
from app.deps import db_session, get_container, page_params
from modules import agents, settings
from modules.identity import Permission, Principal, access
from modules.identity.deps import current_user, require
from modules.runtime import agent_home, delegation_view, metrics, visibility
from modules.runtime.catalog import page as catalog_page
from modules.runtime.limits_router import router as limits_router
from modules.runtime.manager import to_dict
from modules.runtime.models import ACTIVE, AgentRun, AiCall
from modules.runtime.usage_router import router as usage_router

router = APIRouter(prefix="/runs", tags=["runs"])
activity_router = APIRouter(prefix="/agents", tags=["runs"])
models_router = APIRouter(prefix="/models", tags=["models"])
live_router = APIRouter(prefix="/live", tags=["live"])
__all__ = [
    "activity_router",
    "limits_router",
    "live_router",
    "models_router",
    "router",
    "usage_router",
]
run_perm = require(Permission.AGENT_RUN)
manage = require(Permission.AGENT_MANAGE)
MAX_PROMPT = 100_000


class RunIn(BaseModel):
    agent_id: str = Field(max_length=36)
    prompt: str = Field(min_length=1, max_length=MAX_PROMPT)


@router.post("", status_code=201)
async def start_run(
    body: RunIn,
    request: Request,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    # cudzy prywatny agent = 404: inaczej każdy z jego id uruchomiłby go z cudzymi narzędziami i poświadczeniami
    await agents.get_for(s, p, body.agent_id)
    run = await get_container(request).runs.start(
        agent_id=body.agent_id, prompt=body.prompt, owner_id=p.user_id
    )
    return to_dict(run)


@router.get("")
async def list_runs(
    agent_id: str | None = None,
    status: str | None = None,
    since: str | None = None,
    until: str | None = None,
    limit: int = 20,
    offset: int = 0,
    cursor: str | None = None,
    include_children: bool = False,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Historia przebiegów (najnowsze pierwsze, klucz ``created_at + id``); ``cursor`` zamiast ``offset``.
    Widać tylko przebiegi, do których użytkownik ma dostęp (``visibility``)."""
    limit, offset = page_params(limit, offset, 100)
    stmt = select(AgentRun).order_by(AgentRun.created_at.desc(), AgentRun.id.desc())
    scope = visibility.visible_clause(me)
    if scope is not None:
        stmt = stmt.where(scope)
    if not include_children:
        stmt = stmt.where(AgentRun.parent_run_id.is_(None))  # delegacje widać w przebiegu rodzica
    if agent_id:
        stmt = stmt.where(AgentRun.agent_id == agent_id)
    if status:
        stmt = stmt.where(AgentRun.status == status)
    try:
        if since:
            stmt = stmt.where(AgentRun.created_at >= datetime.fromisoformat(since))
        if until:
            stmt = stmt.where(AgentRun.created_at <= datetime.fromisoformat(until))
    except ValueError:
        raise DomainError("runs.bad_date", "Data musi być w formacie ISO 8601.") from None
    if cursor:
        try:
            ts_raw, last_id = base64.urlsafe_b64decode(cursor.encode()).decode().split("|", 1)
            ts = datetime.fromisoformat(ts_raw)
        except (ValueError, UnicodeError):
            raise DomainError("runs.bad_cursor", "Nieprawidłowy kursor.") from None
        stmt = stmt.where(
            or_(
                AgentRun.created_at < ts,
                and_(AgentRun.created_at == ts, AgentRun.id < last_id),
            )
        )
    else:
        stmt = stmt.offset(offset)
    rows = list(await s.scalars(stmt.limit(limit + 1)))
    more = len(rows) > limit
    rows = rows[:limit]
    nxt = None
    if more:
        token = f"{rows[-1].created_at.isoformat()}|{rows[-1].id}"
        nxt = base64.urlsafe_b64encode(token.encode()).decode()
    return {"items": [to_dict(r) for r in rows], "next_cursor": nxt}


@router.get("/metrics")
async def agent_metrics(
    agent_id: str,
    since: str | None = None,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Suma metryk wykonania agenta (czas, tokeny, koszt, narzędzia) po jego uruchomieniach."""
    await agents.get_for(s, p, agent_id)
    try:
        start = datetime.fromisoformat(since) if since else None
    except ValueError:
        raise DomainError("runs.bad_date", "Data musi być w formacie ISO 8601.") from None
    return await metrics.for_agent(s, agent_id, start)


QUEUE_LIMIT = 500
DONE_LIMIT = 50  # ile ostatnich zakończonych zadań pokazuje sekcja „Zakończone”
FINISHED_WINDOW_S = 60  # jak długo wynik zakończonego zadania widać w /queue


@router.get("/queue")
async def run_queue(
    me: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Kolejka zadań agentów: trwające (od najstarszego) i czekające na wolne miejsce w puli (FIFO).
    Widać tylko zadania agentów dostępnych dla użytkownika (cudzy prywatny agent jest pomijany)."""
    # w SQL, przed limitami: inaczej nowsze cudze zadania zajęłyby całą stronę i własne by zniknęły
    mine: list[ColumnElement[bool]] = []
    if (clause := access.visible_clause(agents.Agent, me)) is not None:
        # ``coalesce``: baza ma iść po czasie zakończenia i odsiewać, nie zbierać i sortować przebiegów wszystkich agentów
        visible_ids = select(agents.Agent.id).where(clause)
        mine.append(func.coalesce(AgentRun.agent_id, "").in_(visible_ids))
    rows = list(
        await s.scalars(
            select(AgentRun)
            .where(AgentRun.status.in_(ACTIVE), *mine)
            .order_by(AgentRun.created_at, AgentRun.id)
        )
    )
    names: dict[str, str | None] = {}
    colors: dict[str, str] = {}

    async def known(agent_id: str) -> None:
        try:
            agent = await agents.get_for(s, me, agent_id)
        except DomainError:
            names[agent_id] = None
            return
        names[agent_id] = agent.name
        colors[agent_id] = str((agent.spec.get("avatar") or {}).get("color", "blue"))

    for agent_id in {r.agent_id for r in rows}:
        await known(agent_id)
    now = utcnow()
    recent = list(
        await s.scalars(
            select(AgentRun)
            .where(AgentRun.finished_at >= now - timedelta(seconds=FINISHED_WINDOW_S))
            .where(AgentRun.status.not_in(ACTIVE), *mine)
            .order_by(AgentRun.finished_at.desc())
            .limit(QUEUE_LIMIT)
        )
    )
    last = list(
        await s.scalars(
            select(AgentRun)
            .where(AgentRun.finished_at.is_not(None), AgentRun.status.not_in(ACTIVE), *mine)
            .order_by(AgentRun.finished_at.desc())
            .limit(DONE_LIMIT)
        )
    )
    for agent_id in {r.agent_id for r in [*recent, *last]} - names.keys():
        await known(agent_id)
    finished = [
        {"id": r.id, "agent_id": r.agent_id, "status": r.status}
        for r in recent
        if names[r.agent_id] is not None
    ]

    def item(r: AgentRun, position: int | None) -> dict[str, Any]:
        since = r.started_at if r.status == "running" and r.started_at else r.created_at
        return {
            "id": r.id,
            "agent_id": r.agent_id,
            "agent_name": names[r.agent_id],
            "agent_color": colors.get(r.agent_id, "blue"),
            "status": r.status,
            "created_at": r.created_at,
            "started_at": r.started_at,
            "waiting_ms": int((now - since).total_seconds() * 1000),
            "position": position,
            "model": r.model,
            "runtime": r.runtime,
            "kind": r.kind,
            "context_ref": r.context_ref,
            "conversation_id": r.conversation_id,
        }

    done = [
        {
            **item(r, None),
            "finished_at": r.finished_at,
            "duration_ms": int(
                ((r.finished_at or now) - (r.started_at or r.created_at)).total_seconds() * 1000
            ),
            "error": (r.error or "")[:200] or None,
        }
        for r in last
        if names[r.agent_id] is not None
    ]
    visible = [r for r in rows if names[r.agent_id] is not None]
    running = [item(r, None) for r in visible if r.status == "running"]
    queued = [item(r, i + 1) for i, r in enumerate(r for r in visible if r.status == "queued")]
    limit = max(1, int(await settings.get_value(s, settings.MAX_PARALLEL_RUNS)))
    return {
        "limit": limit,
        "running": running[:QUEUE_LIMIT],
        "queued": queued[:QUEUE_LIMIT],
        "running_total": len(running),
        "queued_total": len(queued),
        "finished": finished,
        "done": done,
    }


def _split(value: str) -> list[str]:
    return [x for x in value.split(",") if x]


@router.get("/activity")
async def activity(
    kind: str = "",
    status: str = "",
    runtime: str = "",
    limit: int = 50,
    offset: int = 0,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Dziennik wszystkich zadań AI: przebiegi agentów (procesy, rozmowy, naprawy, delegacje) i krótkie
    wywołania (pomoc przy tekście, opisy wyników). Najnowsze pierwsze. Zwykły użytkownik widzi swoje, administrator wszystkie.
    Filtry (listy po przecinku): ``kind``, ``status`` (``failed`` obejmuje ``timeout``), ``runtime``."""
    limit, offset = page_params(limit, offset, 200)
    kinds, statuses, runtimes = _split(kind), _split(status), _split(runtime)
    if "failed" in statuses:
        statuses.append("timeout")
    admin = access.is_admin(me)

    def narrow(stmt: Any, model: Any) -> Any:
        if kinds:
            stmt = stmt.where(model.kind.in_(kinds))
        if statuses:
            stmt = stmt.where(model.status.in_(statuses))
        if runtimes:
            stmt = stmt.where(model.runtime.in_(runtimes))
        if not admin:
            stmt = stmt.where(model.owner_id == me.user_id)
        return stmt

    run_where = narrow(select(AgentRun), AgentRun)
    call_where = narrow(select(AiCall), AiCall)
    total = int(await s.scalar(select(func.count()).select_from(run_where.subquery())) or 0) + int(
        await s.scalar(select(func.count()).select_from(call_where.subquery())) or 0
    )
    need = offset + limit
    runs = list(
        await s.scalars(
            run_where.order_by(AgentRun.created_at.desc(), AgentRun.id.desc()).limit(need)
        )
    )
    calls = list(
        await s.scalars(call_where.order_by(AiCall.created_at.desc(), AiCall.id.desc()).limit(need))
    )
    names: dict[str, tuple[str | None, str]] = {}
    for agent_id in {r.agent_id for r in runs}:
        try:
            agent = await agents.get_for(s, me, agent_id)
            names[agent_id] = (
                agent.name,
                str((agent.spec.get("avatar") or {}).get("color", "blue")),
            )
        except DomainError:
            names[agent_id] = (None, "blue")

    # nazwy przebiegów procesów (tabela modułu engine, bez importu modułu), żeby wiersz mówił, którego procesu dotyczy
    refs = {x.context_ref for x in [*runs, *calls] if x.context_ref}
    process_names: dict[str, str] = {}
    if refs:
        found: Any = await s.execute(
            select(column("id"), column("name"))
            .select_from(table("process_runs"))
            .where(column("id").in_(refs))
        )
        process_names = {str(row[0]): str(row[1]) for row in found.all()}

    def run_item(r: AgentRun) -> dict[str, Any]:
        end = r.finished_at
        return {
            "id": r.id,
            "source": "run",
            "kind": r.kind,
            "status": r.status,
            "agent_id": r.agent_id,
            "agent_name": names[r.agent_id][0],
            "agent_color": names[r.agent_id][1],
            "runtime": r.runtime,
            "model": r.model,
            "created_at": r.created_at,
            "finished_at": end,
            "duration_ms": (
                int((end - (r.started_at or r.created_at)).total_seconds() * 1000) if end else None
            ),
            "cost_usd": r.cost_usd,
            "error": (r.error or "")[:200] or None,
            "context_ref": r.context_ref,
            "context_name": process_names.get(r.context_ref or ""),
            "conversation_id": r.conversation_id,
        }

    def call_item(c: AiCall) -> dict[str, Any]:
        return {
            "id": c.id,
            "source": "call",
            "kind": c.kind,
            "status": c.status,
            "agent_id": None,
            "agent_name": None,
            "agent_color": "amber",
            "runtime": c.runtime,
            "model": c.model,
            "created_at": c.created_at,
            "finished_at": c.created_at,
            "duration_ms": c.duration_ms,
            "cost_usd": None,
            "error": None,
            "context_ref": c.context_ref,
            "context_name": process_names.get(c.context_ref or ""),
            "conversation_id": None,
        }

    merged = sorted(
        [run_item(r) for r in runs] + [call_item(c) for c in calls],
        key=lambda x: (x["created_at"], x["id"]),
        reverse=True,
    )
    return {"items": merged[offset:need], "total": total}


@router.get("/{run_id}/events")
async def list_events(
    run_id: str,
    request: Request,
    after: int = 0,
    limit: int = 100,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Zdarzenia przebiegu stronicowane po ``seq`` (surowe zdarzenia — widok zaawansowany)."""
    runs = get_container(request).runs
    await visibility.ensure(s, me, await runs.get(s, run_id))
    limit = max(1, min(limit, 200))
    rows = await runs.events(s, run_id, after=max(0, after), limit=limit + 1)
    page = rows[:limit]
    return {
        "items": [{"seq": e.seq, "kind": e.kind, "data": e.data} for e in page],
        "next_after": page[-1].seq if len(rows) > limit else None,
    }


async def _sub_agent_totals(s: AsyncSession, run_id: str) -> dict[str, Any]:
    """Koszt, tury i liczba przebiegów wszystkich sub-agentów (także pośrednich) danego przebiegu."""
    frontier, total = [run_id], {"runs": 0, "cost_usd": 0.0, "num_turns": 0}
    while frontier:
        rows = list(await s.scalars(select(AgentRun).where(AgentRun.parent_run_id.in_(frontier))))
        for r in rows:
            total["runs"] += 1
            total["cost_usd"] += r.cost_usd or 0.0
            total["num_turns"] += r.num_turns or 0
        frontier = [r.id for r in rows]
    return total


@router.get("/{run_id}")
async def get_run(
    run_id: str,
    request: Request,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    runs = get_container(request).runs
    run = await visibility.ensure(s, me, await runs.get(s, run_id))
    events = await runs.events(s, run_id)
    return {
        **to_dict(run),
        "sub_agents": await _sub_agent_totals(s, run.id),
        "events": [{"seq": e.seq, "kind": e.kind, "data": e.data} for e in events],
    }


@router.get("/{run_id}/delegations")
async def list_delegations(
    run_id: str,
    request: Request,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Zlecenia dla sub-agentów z danego przebiegu (stan na teraz, sekrety zamaskowane)."""
    run = await visibility.ensure(s, me, await get_container(request).runs.get(s, run_id))
    return {"items": await delegation_view.children(s, me, run)}


@router.get("/{run_id}/delegation")
async def get_delegation(
    run_id: str,
    request: Request,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Jedno zlecenie ze ścieżką od przebiegu głównego (podczat tylko do odczytu)."""
    run = await visibility.ensure(s, me, await get_container(request).runs.get(s, run_id))
    return await delegation_view.detail(s, me, run)


@router.get("/{run_id}/stream")
async def stream_run(
    run_id: str, request: Request, me: Principal = Depends(current_user)
) -> StreamingResponse:
    """Server-Sent Events: zapisane zdarzenia, potem na żywo (z deltami tekstu), na końcu `status`."""
    runs = get_container(request).runs
    async with runs.sessionmaker() as s:
        await visibility.ensure(s, me, await runs.get(s, run_id))  # 404 przed otwarciem strumienia

    async def body() -> AsyncIterator[bytes]:
        async for item in runs.stream(run_id):
            if item.get("kind") == "ping":
                yield b": ping\n\n"
                continue
            yield f"data: {json.dumps(item, ensure_ascii=False)}\n\n".encode()

    return StreamingResponse(
        body(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/{run_id}/cancel", status_code=202)
async def cancel_run(
    run_id: str,
    request: Request,
    me: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
) -> dict[str, str]:
    runs = get_container(request).runs
    await visibility.ensure(s, me, await runs.get(s, run_id), edit=True)
    await s.commit()  # nie trzymamy transakcji podczas przerywania
    await runs.cancel(run_id)
    return {"status": "cancelling"}


@router.delete("/{run_id}", status_code=204)
async def delete_run(
    run_id: str,
    request: Request,
    me: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> None:
    """Usuwa wpis historii pracy (z zdarzeniami, delegacjami i artefaktami). Trwającego nie da się usunąć."""
    run = await visibility.ensure(
        s, me, await get_container(request).runs.get(s, run_id), edit=True
    )
    if run.status in ACTIVE:
        raise Conflict(
            "runs.active", "Trwającego uruchomienia nie można usunąć. Najpierw je przerwij."
        )
    await s.delete(run)
    await s.commit()


@models_router.get("")
async def list_models(
    request: Request,
    runtime: str,
    q: str = "",
    limit: int = 50,
    offset: int = 0,
    refresh: bool = False,
    _: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Modele wykonawcy do wyboru: ``{items,total,problem}``; ``problem`` = czemu lista jest pusta."""
    if runtime not in settings.RUNTIMES:
        raise DomainError("models.unknown_runtime", "Nieznany wykonawca.", status_code=422)
    limit, offset = page_params(limit, offset, 200)
    catalog = await get_container(request).runs.catalog.models(s, runtime, refresh=refresh)
    return {**catalog_page(catalog.items, q, limit, offset), "problem": catalog.problem}


@activity_router.get("/{agent_id}/activity")
async def agent_activity(
    agent_id: str, me: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Obciążenie agenta: ile zadań trwa i czeka, ile było w ostatniej godzinie i dobie, jak długo trwają.
    Dostęp jak do samego agenta (cudzy prywatny agent = 404)."""
    await agents.get_for(s, me, agent_id)
    now = utcnow()
    rows = list(
        await s.scalars(
            select(AgentRun).where(
                AgentRun.agent_id == agent_id, AgentRun.created_at >= now - timedelta(days=1)
            )
        )
    )
    active = [
        r
        for r in await s.scalars(
            select(AgentRun).where(AgentRun.agent_id == agent_id, AgentRun.status.in_(ACTIVE))
        )
    ]
    durations = [
        (r.finished_at - r.started_at).total_seconds() * 1000
        for r in rows
        if r.started_at and r.finished_at and r.status == "succeeded"
    ]
    limit = int(await settings.get_value(s, settings.MAX_PARALLEL_RUNS))
    return {
        "running": sum(1 for r in active if r.status == "running"),
        "queued": sum(1 for r in active if r.status == "queued"),
        "last_hour": sum(1 for r in rows if r.created_at >= now - timedelta(hours=1)),
        "last_day": len(rows),
        "avg_ms": int(sum(durations) / len(durations)) if durations else None,
        "limit": max(1, limit),
    }


@activity_router.get("/{agent_id}/dirs")
async def agent_dirs(
    request: Request,
    agent_id: str,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Ścieżki katalogów agenta, tylko dla administratora: stały katalog agenta
    (`<data_dir>/agents/<id>`) i katalog roboczy jego ostatniego przebiegu (`<data_dir>/runs/…`)."""
    if not access.is_admin(me):
        raise Forbidden()
    await agents.get_for(s, me, agent_id)  # cudzy/nieznany agent = 404
    data_dir = Path(get_container(request).settings.data_dir)
    last = await s.scalar(
        select(AgentRun)
        .where(AgentRun.agent_id == agent_id)
        .order_by(AgentRun.created_at.desc(), AgentRun.id.desc())
        .limit(1)
    )
    return {
        "home_dir": str(agent_home.home_path(data_dir, agent_id)),
        "last_workdir": str(data_dir / "runs" / last.workdir) if last else None,
    }


@live_router.get("/snapshot")
async def live_snapshot(
    request: Request, me: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Aktywne uruchomienia, zajęte miejsca i statystyki ostatniej godziny (bez treści)."""
    return await get_container(request).runs.live.snapshot(s, me)


@live_router.get("/stream")
async def live_stream(request: Request, me: Principal = Depends(current_user)) -> StreamingResponse:
    """SSE: ``snapshot``, potem zdarzenia ``run.*``, ``ping`` co 15 s, ``bye`` przy zamknięciu albo
    wygaszaniu węzła, ``replaced`` gdy miejsce przejęła nowsza karta (limit strumieni)."""
    hub = get_container(request).runs.live

    async def body() -> AsyncIterator[bytes]:
        # subskrypcja dopiero przy pierwszej ramce: zerwanie przed startem odpowiedzi jej nie zostawia
        async for item in hub.stream(hub.subscribe(me)):
            if item.get("kind") == "ping":
                yield b": ping\n\n"
                continue
            yield f"data: {json.dumps(item, ensure_ascii=False)}\n\n".encode()

    return StreamingResponse(
        body(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
