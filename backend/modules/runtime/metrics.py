# SPDX-License-Identifier: LicenseRef-ABPM
"""Metryki wykonania agenta: jeden kontrakt niezależny od dostawcy.

Czego dostawca nie podał, to ``None`` — nigdy ``0`` udające pomiar. Nie zawiera argumentów narzędzi ani odpowiedzi
dostawcy (tylko liczby), więc nie omija redakcji.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from modules.runtime.models import AgentRun, RunEvent

FIELDS = (
    "duration_ms",
    "wait_ms",
    "num_turns",
    "input_tokens",
    "output_tokens",
    "cache_read_tokens",
    "cache_write_tokens",
    "cost_usd",
    "tool_calls",
    "tool_errors",
)
_USAGE_KEYS = {
    "input_tokens": ("input_tokens", "prompt_tokens"),
    "output_tokens": ("output_tokens", "completion_tokens"),
    "cache_read_tokens": ("cache_read_input_tokens", "cache_read_tokens"),
    "cache_write_tokens": ("cache_creation_input_tokens", "cache_write_tokens"),
}


def _num(value: Any) -> int | float | None:
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def normalize_usage(usage: dict[str, Any] | None) -> dict[str, int | float | None]:
    """``usage`` dostawcy (Claude: ``input_tokens``, ``cache_read_input_tokens``…) → nazwy kontraktu."""
    usage = usage or {}
    out: dict[str, int | float | None] = {}
    for field, keys in _USAGE_KEYS.items():
        out[field] = next((v for k in keys if (v := _num(usage.get(k))) is not None), None)
    return out


def _ms(start: Any, end: Any) -> int | None:
    return int((end - start).total_seconds() * 1000) if start and end else None


def for_run(run: AgentRun, tool_calls: int | None, tool_errors: int | None) -> dict[str, Any]:
    return {
        "duration_ms": _ms(run.started_at, run.finished_at),
        "wait_ms": _ms(run.created_at, run.started_at),
        "num_turns": run.num_turns,
        **normalize_usage(run.usage),
        "cost_usd": run.cost_usd,
        "tool_calls": tool_calls,
        "tool_errors": tool_errors,
        "model": run.model,
        "runtime": run.runtime,
    }


async def load(s: AsyncSession, run_ids: list[str]) -> dict[str, dict[str, Any]]:
    """Metryki wielu uruchomień naraz (bez pobierania treści zdarzeń)."""
    if not run_ids:
        return {}
    runs = {r.id: r for r in await s.scalars(select(AgentRun).where(AgentRun.id.in_(run_ids)))}
    calls: dict[str, int] = {}
    errors: dict[str, int] = {}
    rows = await s.execute(
        select(RunEvent.run_id, RunEvent.kind, func.count())
        .where(RunEvent.run_id.in_(run_ids), RunEvent.kind.in_(("tool_use", "tool_result")))
        .group_by(RunEvent.run_id, RunEvent.kind)
    )
    seen_events: set[str] = set()
    for run_id, kind, n in rows:
        seen_events.add(run_id)
        if kind == "tool_use":
            calls[run_id] = int(n)
    err_rows = await s.execute(
        select(RunEvent.run_id, func.count())
        .where(
            RunEvent.run_id.in_(run_ids),
            RunEvent.kind == "tool_result",
            RunEvent.data["is_error"].as_boolean().is_(True),
        )
        .group_by(RunEvent.run_id)
    )
    for run_id, n in err_rows:
        errors[run_id] = int(n)
    return {
        rid: for_run(
            run,
            calls.get(rid, 0) if rid in seen_events else None,
            errors.get(rid, 0) if rid in seen_events else None,
        )
        for rid, run in runs.items()
    }


def total(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Suma metryk (pole bez żadnego pomiaru zostaje ``None``)."""
    out: dict[str, Any] = {}
    for field in FIELDS:
        values = [v for m in items if (v := m.get(field)) is not None]
        out[field] = sum(values) if values else None
    return out


async def for_agent(
    s: AsyncSession, agent_id: str, since: Any = None, limit: int = 1000
) -> dict[str, Any]:
    """Agregacja metryk agenta po ostatnich ``limit`` uruchomieniach (opcjonalnie od ``since``)."""
    stmt = select(AgentRun.id).where(AgentRun.agent_id == agent_id)
    if since is not None:
        stmt = stmt.where(AgentRun.created_at >= since)
    ids = list(await s.scalars(stmt.order_by(AgentRun.created_at.desc()).limit(limit)))
    per_run = await load(s, ids)
    return {"runs": len(ids), **total(list(per_run.values()))}
