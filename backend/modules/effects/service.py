# SPDX-License-Identifier: LicenseRef-ABPM
"""Zapis i odczyt dziennika skutków. Sama obserwacja: nic tu nie cofa, nie opóźnia ani nie blokuje wywołań."""

from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy import ColumnElement, and_, case, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import crypto, world
from app.core.errors import NotFound
from app.core.redaction import redact, redact_message
from modules.effects.models import Effect
from modules.engine import ProcessRun, StepRun
from modules.engine import visibility as engine_visibility
from modules.identity import Principal, access
from modules.processes import Process
from modules.runtime import AgentRun
from modules.runtime import visibility as runtime_visibility
from modules.services import EffectCall, EffectResult

log = logging.getLogger(__name__)

MAX_ARGS = 4000
MAX_ERROR = 500
MAX_PAGE = 100
CLOSED = "Bliźniak nie zostawia skutków w dzienniku."


def stored_args(args: dict[str, Any]) -> tuple[str, bool]:
    """Argumenty do zapisu. Redakcja przed skróceniem, żeby obcięty sekret nie ominął wzorców."""
    text = json.dumps(redact(args, text=True), ensure_ascii=False, default=str)
    return text[:MAX_ARGS], len(text) > MAX_ARGS


class Journal:
    """Implementacja portu ``services.EffectJournal``."""

    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        self.sessionmaker = sessionmaker

    async def begin(self, call: EffectCall) -> str | None:
        """Wpis przed wysłaniem. Jest „niepewny”, dopóki ``finish`` go nie poprawi, więc awaria w trakcie
        wywołania nie wymaga żadnego odzyskiwania."""
        return await self._add(call, EffectResult(outcome="uncertain"))

    async def finish(
        self, effect_id: str | None, call: EffectCall, result: EffectResult | None
    ) -> None:
        world.forbid("effects", CLOSED)
        if effect_id is None:
            if result is not None:
                await self._add(call, result)
            return
        async with self.sessionmaker() as s:
            if result is None:
                await s.execute(delete(Effect).where(Effect.id == effect_id))
            else:
                await s.execute(
                    update(Effect).where(Effect.id == effect_id).values(**result_values(result))
                )
            await s.commit()

    async def _add(self, call: EffectCall, result: EffectResult) -> str | None:
        world.forbid("effects", CLOSED)
        async with self.sessionmaker() as s:
            agent_run, process_run, step = await origin(s, call.run_id, call.step_run_id)
            if agent_run is None and process_run is None:
                log.warning("Skutek bez przebiegu %s nie został zapisany", call.run_id)
                return None
            row = new_effect(call, agent_run, process_run, step, result)
            s.add(row)
            await s.commit()
            return row.id


def new_effect(
    call: EffectCall,
    agent_run: str | None,
    process_run: str | None,
    step: StepRun | None,
    result: EffectResult,
) -> Effect:
    args, truncated = stored_args(shown_args(call.kind, call.args))
    return Effect(
        agent_run_id=agent_run,
        process_run_id=process_run,
        step_run_id=step.id if step else None,
        step_id=step.step_id if step else None,
        step_title=step.title if step else None,
        kind=call.kind,
        service_id=call.service_id,
        service_name=call.service_name,
        operation=call.operation,
        environment=call.environment,
        used_environment=call.used_environment,
        title=call.title,
        effect_class=call.effect_class,
        args=args,
        args_truncated=truncated,
        started_at=call.started_at,
        **result_values(result),
    )


def shown_args(kind: str, args: dict[str, Any]) -> dict[str, Any]:
    """Argumenty, które zostają w dzienniku. Treść wiadomości widać tylko, dopóki czeka w poczekalni."""
    return {k: v for k, v in args.items() if k != "body"} if kind == "mail" else args


def result_values(result: EffectResult) -> dict[str, Any]:
    return {
        "outcome": result.outcome,
        "status": result.status,
        "error": redact_message(result.error, MAX_ERROR) if result.error else None,
        "duration_ms": result.duration_ms,
    }


async def origin(
    s: AsyncSession, run_id: str, step_run_id: str | None
) -> tuple[str | None, str | None, StepRun | None]:
    """(przebieg agenta, przebieg procesu, krok). Sub-agent dziedziczy proces i krok przebiegu głównego."""
    agent = await s.get(AgentRun, run_id)
    if agent is None:
        process = await s.get(ProcessRun, run_id)
        step = await s.get(StepRun, step_run_id) if step_run_id else None
        return None, process.id if process else None, step
    root = agent
    while root.parent_run_id:
        parent = await s.get(AgentRun, root.parent_run_id)
        if parent is None:
            break
        root = parent
    process = await s.get(ProcessRun, root.context_ref) if root.context_ref else None
    if process is None:
        return agent.id, None, None
    # silnik podaje rekord kroku jako rozmowę przebiegu agenta
    step = await s.get(StepRun, root.conversation_id) if root.conversation_id else None
    return agent.id, process.id, step if step and step.run_id == process.id else None


def to_dict(e: Effect) -> dict[str, Any]:
    args, truncated = e.args, e.args_truncated
    if e.outcome == "waiting" and e.kind == "mail" and e.payload is not None:
        try:
            args, truncated = stored_args(crypto.unseal(e.payload, f"effect:{e.id}:args"))
        except ValueError:
            log.warning("Nie da się odczytać treści skutku %s", e.id)
    return {
        "id": e.id,
        "agent_run_id": e.agent_run_id,
        "process_run_id": e.process_run_id,
        "step_id": e.step_id,
        "step_title": e.step_title,
        "service_id": e.service_id,
        "service_name": e.service_name,
        "operation": e.operation,
        "environment": e.used_environment or e.environment,
        "title": e.title or e.operation,
        "effect_class": e.effect_class,
        "outcome": e.outcome,
        "status": e.status,
        "error": e.error,
        "args": args,
        "args_truncated": truncated,
        "kind": e.kind,
        "send_at": e.send_at.isoformat() if e.send_at else None,
        "undecided": undecided(e),
        "started_at": e.started_at.isoformat(),
        "duration_ms": e.duration_ms,
    }


def definite(status: int | None) -> bool:
    """Usługa jednoznacznie odpowiedziała, że nie wykonała zapisu. Bez odpowiedzi i przy 5xx nie wiadomo."""
    return status is not None and status != 202 and status < 500


def undecided(e: Effect) -> bool:
    """Czy wynik skutku z poczekalni musi rozstrzygnąć człowiek."""
    return e.held and e.outcome == "uncertain" and not definite(e.status)


def needs_human() -> ColumnElement[bool]:
    """Skutki, z którymi człowiek może coś zrobić: czekające i z wynikiem do rozstrzygnięcia (``undecided`` w SQL)."""
    unclear = or_(Effect.status.is_(None), Effect.status == 202, Effect.status >= 500)
    return or_(
        Effect.outcome == "waiting",
        and_(Effect.held.is_(True), Effect.outcome == "uncertain", unclear),
    )


def editable(p: Principal) -> ColumnElement[bool] | None:
    """Skutki, które osoba może zatrzymać: z własnych przebiegów i z przebiegów jej procesów. ``None`` = wszystkie."""
    if access.is_admin(p):
        return None
    mine = select(Process.id).where(Process.owner_id == p.user_id)
    runs = select(ProcessRun.id).where(
        or_(ProcessRun.owner_id == p.user_id, ProcessRun.process_id.in_(mine))
    )
    own = select(AgentRun.id).where(AgentRun.owner_id == p.user_id)
    return or_(Effect.process_run_id.in_(runs), Effect.agent_run_id.in_(own))


async def list_waiting(
    s: AsyncSession, p: Principal, *, unclear: bool = False, limit: int = 50, offset: int = 0
) -> dict[str, Any]:
    """Skutki w poczekalni, które osoba może zatrzymać, najbliższe wysłania najpierw. ``unclear`` dodaje te, których
    wynik musi rozstrzygnąć."""
    where: list[ColumnElement[bool]] = [needs_human() if unclear else Effect.outcome == "waiting"]
    if (mine := editable(p)) is not None:
        where.append(mine)
    total = await s.scalar(select(func.count()).select_from(Effect).where(*where)) or 0
    rows = await s.scalars(
        select(Effect)
        .where(*where)
        .order_by(Effect.send_at, Effect.id)
        .limit(max(1, min(limit, MAX_PAGE)))
        .offset(max(0, offset))
    )
    return {"items": [to_dict(e) for e in rows], "total": total}


async def get_editable(s: AsyncSession, p: Principal, effect_id: str) -> Effect:
    """Skutek do zatrzymania albo rozstrzygnięcia: właściciel procesu, osoba prowadząca przebieg i administrator
    (te same funkcje dostępu co przerwanie przebiegu). Cudzy wygląda jak nieistniejący."""
    e = await s.get(Effect, effect_id)
    if e is not None:
        process = await s.get(ProcessRun, e.process_run_id) if e.process_run_id else None
        if process is not None and await engine_visibility.can_access(s, p, process, edit=True):
            return e
        agent = await s.get(AgentRun, e.agent_run_id) if e.agent_run_id else None
        if agent is not None and await runtime_visibility.can_access(s, p, agent, edit=True):
            return e
    raise NotFound("skutek", effect_id)


async def _page(
    s: AsyncSession, where: ColumnElement[bool], limit: int, offset: int
) -> dict[str, Any]:
    total = await s.scalar(select(func.count()).select_from(Effect).where(where)) or 0
    uncertain = (
        await s.scalar(
            select(func.count()).select_from(Effect).where(where, Effect.outcome == "uncertain")
        )
        or 0
    )
    rows = await s.scalars(
        select(Effect)
        .where(where)
        # to, co człowiek może jeszcze zatrzymać albo musi rozstrzygnąć, nie może zniknąć na dalszej stronie
        .order_by(case((needs_human(), 0), else_=1), Effect.started_at, Effect.id)
        .limit(max(1, min(limit, MAX_PAGE)))
        .offset(max(0, offset))
    )
    waiting = (
        await s.scalar(
            select(func.count()).select_from(Effect).where(where, Effect.outcome == "waiting")
        )
        or 0
    )
    return {
        "items": [to_dict(e) for e in rows],
        "total": total,
        "uncertain": uncertain,
        "waiting": waiting,
    }


async def for_process_run(
    s: AsyncSession, run_id: str, *, limit: int = 50, offset: int = 0
) -> dict[str, Any]:
    """Skutki przebiegu procesu razem z jego gałęziami, w kolejności wywołań."""
    tree = select(ProcessRun.id).where(ProcessRun.id == run_id).cte("run_tree", recursive=True)
    tree = tree.union(select(ProcessRun.id).join(tree, ProcessRun.parent_run_id == tree.c.id))
    return await _page(s, Effect.process_run_id.in_(select(tree.c.id)), limit, offset)


async def for_agent_run(
    s: AsyncSession, run_id: str, *, limit: int = 50, offset: int = 0
) -> dict[str, Any]:
    """Skutki przebiegu agenta razem z jego sub-agentami, w kolejności wywołań."""
    tree = select(AgentRun.id).where(AgentRun.id == run_id).cte("run_tree", recursive=True)
    tree = tree.union(select(AgentRun.id).join(tree, AgentRun.parent_run_id == tree.c.id))
    return await _page(s, Effect.agent_run_id.in_(select(tree.c.id)), limit, offset)
