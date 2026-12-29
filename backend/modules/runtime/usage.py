# SPDX-License-Identifier: LicenseRef-ABPM
"""Zapis zużycia AI per wywołanie CLI (tabela ``ai_usage``): start przebiegu, jego koniec i krótkie zapytania.

Źródło wywołania (``SOURCES``) mówi, skąd przyszła praca: rozmowa, czat na stronie, rozmowa w aplikacji na pulpicie, Budowniczy (agent z zakresem
budowania w XBPM), proces, ręczne uruchomienie agenta, asystent napraw albo pomoc AI przy tekście i polach.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import column, select, table, update
from sqlalchemy.ext.asyncio import AsyncSession

from modules.runtime.metrics import normalize_usage
from modules.runtime.models import AgentRun, AiUsage

SOURCES = (
    "chat",
    "page",
    "desktop",
    "mobile",
    "builder",
    "process",
    "agent",
    "repair",
    "assist",
    "relations",
)
#: rodzaj przebiegu → źródło (delegacja dziedziczy po rodzicu)
RUN_SOURCE = {"chat": "chat", "process": "process", "repair": "repair", "agent": "agent"}
#: rodzaj krótkiego zapytania → źródło (``process_ai`` z przebiegiem procesu to proces)
CALL_SOURCE = {
    "text_assist": "assist",
    "designer": "assist",
    "page_style": "assist",
    "repair": "repair",
    "relations": "relations",
}


def counts(usage: dict[str, Any] | None) -> dict[str, int]:
    """Liczniki tokenów z ``usage`` dostawcy (brak pomiaru = 0, bo to sumy do statystyk)."""
    norm = normalize_usage(usage)
    out = {k: int(v or 0) for k, v in norm.items()}
    out["tokens"] = sum(out.values())
    return out


async def _process_of(s: AsyncSession, process_run_id: str | None) -> str | None:
    """Proces przebiegu (tabela modułu engine, bez importu modułu)."""
    if not process_run_id:
        return None
    found = await s.scalar(
        select(column("process_id"))
        .select_from(table("process_runs"))
        .where(column("id") == process_run_id)
    )
    return str(found) if found else None


async def start_run(s: AsyncSession, run: AgentRun, source: str | None) -> AiUsage:
    """Wiersz zużycia przy starcie przebiegu agenta. Delegacja bierze źródło, proces i rozmowę rodzica."""
    process_run = run.context_ref if run.kind == "process" else None
    conversation = run.conversation_id if run.kind == "chat" else None
    if run.parent_run_id:
        parent = await s.scalar(select(AiUsage).where(AiUsage.run_id == run.parent_run_id))
        if parent is not None:
            source = parent.source
            process_run = parent.process_run_id
            conversation = parent.conversation_id
    row = AiUsage(
        source=source or RUN_SOURCE.get(run.kind, "agent"),
        kind=run.kind,
        status=run.status,
        runtime=run.runtime,
        model=run.model,
        owner_id=run.owner_id,
        agent_id=run.agent_id,
        run_id=run.id,
        conversation_id=conversation,
        process_id=await _process_of(s, process_run),
        process_run_id=process_run,
        input_tokens=0,
        output_tokens=0,
        cache_read_tokens=0,
        cache_write_tokens=0,
        tokens=0,
        created_at=run.created_at,
    )
    s.add(row)
    return row


async def finish_run(s: AsyncSession, run: AgentRun) -> None:
    """Liczby końca przebiegu: tokeny, koszt z CLI, tury, czas wykonania (bez kolejki)."""
    row = await s.scalar(select(AiUsage).where(AiUsage.run_id == run.id))
    if row is None:  # przebieg sprzed tabeli zużycia
        row = await start_run(s, run, None)
    row.status = run.status
    row.runtime = run.runtime
    row.model = run.model
    for key, value in counts(run.usage).items():
        setattr(row, key, value)
    row.cost_usd = run.cost_usd
    row.num_turns = run.num_turns
    row.finished_at = run.finished_at
    row.duration_ms = _ms(run.started_at, run.finished_at)


def _ms(start: datetime | None, end: datetime | None) -> int | None:
    return int((end - start).total_seconds() * 1000) if start and end else None


async def mark_failed(s: AsyncSession, run_ids: list[str], status: str, now: datetime) -> None:
    """Przebiegi przerwane restartem serwera kończą się bez liczb."""
    if run_ids:
        await s.execute(
            update(AiUsage)
            .where(AiUsage.run_id.in_(run_ids), AiUsage.finished_at.is_(None))
            .values(status=status, finished_at=now)
        )


async def record_call(
    s: AsyncSession,
    *,
    kind: str,
    owner_id: str | None,
    context_ref: str | None,
    status: str,
    runtime: str | None,
    model: str | None,
    duration_ms: int,
    result: dict[str, Any] | None,
    now: datetime,
) -> None:
    """Krótkie zapytanie do AI (bez agenta): jeden wiersz z liczbami z wyniku CLI, jeśli je podało."""
    process_id = await _process_of(s, context_ref)
    source = CALL_SOURCE.get(kind) or (
        "process" if process_id or kind == "process_ai" else "assist"
    )
    result = result or {}
    cost = result.get("cost_usd")
    turns = result.get("num_turns")
    s.add(
        AiUsage(
            source=source,
            kind=kind,
            status=status,
            runtime=runtime,
            model=model,
            owner_id=owner_id,
            process_id=process_id,
            process_run_id=context_ref if process_id else None,
            **counts(result.get("usage")),
            cost_usd=float(cost) if isinstance(cost, int | float) else None,
            num_turns=int(turns) if isinstance(turns, int) else None,
            duration_ms=duration_ms,
            created_at=now,
            finished_at=now,
        )
    )
