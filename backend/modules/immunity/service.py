# SPDX-License-Identifier: LicenseRef-ABPM
"""Obserwator narzędzi i raport. Nic tu nie blokuje, nie opóźnia ani nie zmienia wywołań."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Mapping
from datetime import timedelta
from typing import Any

from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import utcnow
from app.core.redaction import redact
from app.core.taint import CLEAN, OWN_DATA, Mark, foreign, join, sources_to_json
from modules import engine, objects, runtime
from modules.engine import ProcessRun, StepRun
from modules.identity import Principal
from modules.immunity.models import TaintFinding
from modules.runtime import AgentRun, delegation, provenance
from modules.services import ToolShape, Via, control_args, mark_of

log = logging.getLogger(__name__)

MAX_VALUE = 200
#: ile argumentów sterujących jednego wywołania zapisujemy
MAX_ARGS = 20
MAX_PAGE = 100
MAX_DAYS = 365
#: ile dokumentów wiedzy wymieniamy z nazwy jako źródła
MAX_TITLES = 5
_KNOWLEDGE = frozenset({"knowledge_search", "knowledge_read"})
_RECORDS = frozenset({"objects_search", "objects_get"})


def shown(value: Any) -> str:
    """Wartość do raportu. Redakcja przed skróceniem, żeby obcięty sekret nie ominął wzorców."""
    clean = redact({"value": value}, text=True)["value"]
    text = clean if isinstance(clean, str) else json.dumps(clean, ensure_ascii=False, default=str)
    return text[:MAX_VALUE] + ("…" if len(text) > MAX_VALUE else "")


class Watch:
    """Implementacja portu ``services.ToolWatch``. Własne błędy zostają w logu."""

    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        self.sessionmaker = sessionmaker
        #: narzędzia jednego agenta kończą się równolegle, a lista źródeł to odczyt i zapis
        self._reading = asyncio.Lock()

    async def step_call(
        self,
        run_id: str,
        step_run_id: str,
        shape: ToolShape,
        args: Mapping[str, Any],
        marks: Mapping[str, Mark],
    ) -> None:
        try:
            async with self.sessionmaker() as s:
                run = await s.get(ProcessRun, run_id)
                step = await s.get(StepRun, step_run_id)
                if run is not None and _add(s, shape, args, marks, "step", None, run, step):
                    await s.commit()
        except Exception:
            log.warning("Raport pochodzenia: pominięty krok przebiegu %s", run_id, exc_info=True)

    async def agent_call(
        self, run_id: str, shape: ToolShape, args: Mapping[str, Any], via: Via
    ) -> None:
        try:
            async with self.sessionmaker() as s:
                agent = await s.get(AgentRun, run_id)
                mark = provenance.of_run(agent) if agent is not None else None
                if agent is None or mark is None or not mark.foreign:
                    return
                run, step = await _process_of(s, agent)
                if _add(s, shape, args, mark, via, agent, run, step):
                    await s.commit()
        except Exception:
            log.warning("Raport pochodzenia: pominięte %s w %s", shape.name, run_id, exc_info=True)

    async def agent_read(self, run_id: str, mark: Mark) -> None:
        if mark == CLEAN:
            return
        try:
            async with self._reading, self.sessionmaker() as s:
                await provenance.worsen(s, run_id, mark)
                await s.commit()
        except Exception:
            log.warning("Pochodzenie danych przebiegu %s pominięte", run_id, exc_info=True)

    async def builtin_read(self, run_id: str, name: str, value: Any) -> None:
        try:
            async with self.sessionmaker() as s:
                mark = await _builtin_mark(s, run_id, name, value)
        except Exception:
            log.warning("Pochodzenie wyniku %s w %s pominięte", name, run_id, exc_info=True)
            return
        await self.agent_read(run_id, mark)


def _add(
    s: AsyncSession,
    shape: ToolShape,
    args: Mapping[str, Any],
    marks: Mark | Mapping[str, Mark],
    via: Via,
    agent: AgentRun | None,
    run: ProcessRun | None,
    step: StepRun | None,
) -> int:
    """Wpisy dla obcych argumentów sterujących. ``marks``: jedna etykieta (agent) albo osobna dla argumentu (krok)."""
    added = 0
    for arg in control_args(shape, args):
        mark = marks if isinstance(marks, Mark) else mark_of(arg.path, marks)
        if mark is None or not mark.foreign:
            continue
        s.add(
            TaintFinding(
                agent_run_id=agent.id if agent else None,
                process_run_id=run.id if run else None,
                process_id=run.process_id if run else None,
                process_name=run.name if run else None,
                step_id=step.step_id if step else None,
                step_title=step.title if step else None,
                via=via,
                service_id=shape.service_id,
                service_name=shape.service_name[:200],
                tool=shape.name[:160],
                title=(shape.title or shape.name)[:200],
                argument=arg.path[:200],
                kind=arg.kind,
                value=shown(arg.value),
                sources=sources_to_json(mark.sources),
                confirmed=mark.confirmed,
            )
        )
        added += 1
        if added >= MAX_ARGS:
            break
    return added


async def _process_of(s: AsyncSession, agent: AgentRun) -> tuple[ProcessRun | None, StepRun | None]:
    """Przebieg procesu i krok agenta. Sub-agent dziedziczy je po przebiegu głównym."""
    root = agent
    while root.parent_run_id:
        parent = await s.get(AgentRun, root.parent_run_id)
        if parent is None:
            break
        root = parent
    run = await s.get(ProcessRun, root.context_ref) if root.context_ref else None
    if run is None:
        return None, None
    # silnik podaje rekord kroku jako rozmowę przebiegu agenta
    step = await s.get(StepRun, root.conversation_id) if root.conversation_id else None
    return run, step if step is not None and step.run_id == run.id else None


async def _builtin_mark(s: AsyncSession, run_id: str, name: str, value: Any) -> Mark:
    """Pochodzenie wyniku narzędzia wbudowanego. Czego nie umiemy rozstrzygnąć, to własne dane firmy."""
    if name == engine.excerpts.TOOL:
        return CLEAN  # treść z polecenia, jej pochodzenie przebieg agenta ma od startu
    data = getattr(value, "value", value)  # ``RichResult`` niesie wartość obok obrazów
    if name == delegation.DELEGATE:
        # wynik ma pochodzenie tego sub-agenta. Równoległych nie rozróżniamy, więc liczą się wszyscy
        children = await s.scalars(select(AgentRun).where(AgentRun.parent_run_id == run_id))
        return join(OWN_DATA, *(provenance.of_run(c) for c in children))
    if not isinstance(data, dict):
        return OWN_DATA  # komunikat, np. „nic nie znaleziono”
    if name in _KNOWLEDGE:
        found = data.get("wyniki")
        items = found if isinstance(found, list) else [data]
        titles = [str(x.get("title") or "") for x in items if isinstance(x, dict)]
        return join(*(foreign("knowledge", t) for t in list(dict.fromkeys(titles))[:MAX_TITLES]))
    if name in _RECORDS:
        found = data.get("items")
        items = found if isinstance(found, list) else [data]
        ids = [str(x["record_id"]) for x in items if isinstance(x, dict) and x.get("record_id")]
        return await objects.records.origin(s, ids)
    return OWN_DATA


# ---------------------------------------------------------------- odczyt


def to_dict(f: TaintFinding) -> dict[str, Any]:
    return {
        "id": f.id,
        "agent_run_id": f.agent_run_id,
        "process_run_id": f.process_run_id,
        "step_id": f.step_id,
        "step_title": f.step_title,
        "via": f.via,
        "service_id": f.service_id,
        "service_name": f.service_name,
        "tool": f.tool,
        "title": f.title or f.tool,
        "argument": f.argument,
        "kind": f.kind,
        "value": f.value,
        "sources": f.sources,
        "confirmed": f.confirmed,
        "created_at": f.created_at.isoformat(),
    }


async def _page(
    s: AsyncSession, where: ColumnElement[bool], limit: int, offset: int
) -> dict[str, Any]:
    total = await s.scalar(select(func.count()).select_from(TaintFinding).where(where)) or 0
    rows = await s.scalars(
        select(TaintFinding)
        .where(where)
        .order_by(TaintFinding.created_at, TaintFinding.id)
        .limit(max(1, min(limit, MAX_PAGE)))
        .offset(max(0, offset))
    )
    return {"items": [to_dict(f) for f in rows], "total": total}


async def for_process_run(
    s: AsyncSession, run_id: str, *, limit: int = 50, offset: int = 0
) -> dict[str, Any]:
    """Obserwacje przebiegu procesu razem z jego gałęziami, w kolejności wywołań."""
    tree = select(ProcessRun.id).where(ProcessRun.id == run_id).cte("run_tree", recursive=True)
    tree = tree.union(select(ProcessRun.id).join(tree, ProcessRun.parent_run_id == tree.c.id))
    return await _page(s, TaintFinding.process_run_id.in_(select(tree.c.id)), limit, offset)


async def for_agent_run(
    s: AsyncSession, run_id: str, *, limit: int = 50, offset: int = 0
) -> dict[str, Any]:
    """Obserwacje przebiegu agenta razem z jego sub-agentami, w kolejności wywołań."""
    tree = select(AgentRun.id).where(AgentRun.id == run_id).cte("run_tree", recursive=True)
    tree = tree.union(select(AgentRun.id).join(tree, AgentRun.parent_run_id == tree.c.id))
    return await _page(s, TaintFinding.agent_run_id.in_(select(tree.c.id)), limit, offset)


def _visible(p: Principal) -> ColumnElement[bool] | None:
    """Widać obserwacje z przebiegów, które osoba i tak może otworzyć (``None`` = wszystkie)."""
    process_runs, agent_runs = (
        engine.visibility.visible_clause(p),
        runtime.visibility.visible_clause(p),
    )
    if process_runs is None or agent_runs is None:
        return None
    return or_(
        TaintFinding.process_run_id.in_(select(ProcessRun.id).where(process_runs)),
        and_(
            TaintFinding.process_run_id.is_(None),
            TaintFinding.agent_run_id.in_(select(AgentRun.id).where(agent_runs)),
        ),
    )


async def report(
    s: AsyncSession, p: Principal, *, days: int = 30, limit: int = 25, offset: int = 0
) -> dict[str, Any]:
    """Gdzie obca wartość steruje narzędziem: grupy (proces, krok, narzędzie, argument) od najczęstszych, z liczbą
    wywołań i ostatnim przykładem."""
    where = TaintFinding.created_at >= utcnow() - timedelta(days=max(1, min(days, MAX_DAYS)))
    if (visible := _visible(p)) is not None:
        where = and_(where, visible)
    keys = (
        TaintFinding.process_id,
        TaintFinding.step_id,
        TaintFinding.via,
        TaintFinding.service_id,
        TaintFinding.service_name,
        TaintFinding.tool,
        TaintFinding.argument,
        TaintFinding.kind,
        TaintFinding.confirmed,
    )
    calls = func.count()
    groups = select(
        *keys,
        calls.label("calls"),
        func.count(
            func.distinct(func.coalesce(TaintFinding.process_run_id, TaintFinding.agent_run_id))
        ).label("runs"),
        func.max(TaintFinding.created_at).label("last_at"),
    )
    grouped = groups.where(where).group_by(*keys)
    total = await s.scalar(select(func.count()).select_from(grouped.subquery())) or 0
    rows = await s.execute(
        grouped.order_by(calls.desc(), func.max(TaintFinding.created_at).desc(), *keys)
        .limit(max(1, min(limit, MAX_PAGE)))
        .offset(max(0, offset))
    )
    items = []
    for row in rows.all():
        same = [k.is_(None) if v is None else k == v for k, v in zip(keys, row, strict=False)]
        last = await s.scalar(
            select(TaintFinding)
            .where(where, *same)
            .order_by(TaintFinding.created_at.desc(), TaintFinding.id)
            .limit(1)
        )
        if last is not None:  # przebieg usunięty między zapytaniami
            items.append(
                {
                    **to_dict(last),
                    "process_id": last.process_id,
                    "process_name": last.process_name,
                    "calls": row.calls,
                    "runs": row.runs,
                }
            )
    return {"items": items, "total": total, "days": max(1, min(days, MAX_DAYS))}
