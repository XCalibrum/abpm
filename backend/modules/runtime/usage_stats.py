# SPDX-License-Identifier: LicenseRef-ABPM
"""Statystyki zużycia AI dla administratora (tabela ``ai_usage``): sumy, przebieg w czasie, grupy i pojedyncze wywołania.

Nazwy procesów, agentów i użytkowników z tabel innych modułów czytamy lekko (``table``/``column``), bez importu modułów,
które same zależą od runtime.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal

from sqlalchemy import column, func, select, table
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import listing
from modules.runtime.models import AiUsage

GroupBy = Literal["process", "agent", "user", "model", "source"]
GROUP_SORTS = ("cost", "tokens", "calls", "avg_ms", "max_ms")
CALL_SORTS = ("created", "cost", "tokens", "duration", "turns")
FAILED = ("failed", "timeout")
MAX_BUCKETS = 400


@dataclass(frozen=True)
class Filters:
    since: datetime | None = None
    until: datetime | None = None
    process_id: str | None = None
    agent_id: str | None = None
    user_id: str | None = None
    model: str | None = None
    source: str | None = None
    runtime: str | None = None

    def where(self) -> list[Any]:
        out: list[Any] = []
        if self.since:
            out.append(AiUsage.created_at >= self.since)
        if self.until:
            out.append(AiUsage.created_at < self.until)
        for col, value in (
            (AiUsage.process_id, self.process_id),
            (AiUsage.agent_id, self.agent_id),
            (AiUsage.owner_id, self.user_id),
            (AiUsage.model, self.model),
            (AiUsage.source, self.source),
            (AiUsage.runtime, self.runtime),
        ):
            if wanted := listing.picked(value):
                out.append(col.in_(wanted))
        return out


def _aggregates() -> list[Any]:
    return [
        func.count().label("calls"),
        func.coalesce(func.sum(AiUsage.tokens), 0).label("tokens"),
        func.coalesce(func.sum(AiUsage.input_tokens), 0).label("input_tokens"),
        func.coalesce(func.sum(AiUsage.output_tokens), 0).label("output_tokens"),
        func.coalesce(func.sum(AiUsage.cache_read_tokens), 0).label("cache_read_tokens"),
        func.coalesce(func.sum(AiUsage.cache_write_tokens), 0).label("cache_write_tokens"),
        func.sum(AiUsage.cost_usd).label("cost_usd"),
        func.avg(AiUsage.duration_ms).label("avg_ms"),
        func.max(AiUsage.duration_ms).label("max_ms"),
        func.sum(func.coalesce(AiUsage.num_turns, 0)).label("turns"),
        func.max(AiUsage.created_at).label("last_at"),
    ]


def _numbers(row: Any) -> dict[str, Any]:
    cost = row.cost_usd
    return {
        "calls": int(row.calls or 0),
        "tokens": int(row.tokens or 0),
        "input_tokens": int(row.input_tokens or 0),
        "output_tokens": int(row.output_tokens or 0),
        "cache_read_tokens": int(row.cache_read_tokens or 0),
        "cache_write_tokens": int(row.cache_write_tokens or 0),
        "cost_usd": round(float(cost), 6) if cost is not None else None,
        "avg_ms": int(row.avg_ms) if row.avg_ms is not None else None,
        "max_ms": int(row.max_ms) if row.max_ms is not None else None,
        "turns": int(row.turns or 0),
    }


def unit_for(since: datetime | None, until: datetime | None) -> str:
    """Krok wykresu: godzina do 2 dni, dzień do ~3 miesięcy, dalej miesiąc."""
    if since is None:
        return "month"
    span = (until or datetime.now(since.tzinfo)) - since
    if span <= timedelta(days=2):
        return "hour"
    if span <= timedelta(days=93):
        return "day"
    return "month"


def _floor(ts: datetime, unit: str) -> datetime:
    if unit == "hour":
        return ts.replace(minute=0, second=0, microsecond=0)
    day = ts.replace(hour=0, minute=0, second=0, microsecond=0)
    return day.replace(day=1) if unit == "month" else day


def _next(ts: datetime, unit: str) -> datetime:
    if unit == "hour":
        return ts + timedelta(hours=1)
    if unit == "day":
        return ts + timedelta(days=1)
    return (ts.replace(day=28) + timedelta(days=4)).replace(day=1)


def _label(ts: datetime, unit: str) -> str:
    return ts.strftime({"hour": "%Y-%m-%dT%H:00", "day": "%Y-%m-%d", "month": "%Y-%m"}[unit])


async def summary(s: AsyncSession, f: Filters, tz_offset: int = 0) -> dict[str, Any]:
    """Kafelki (sumy, średni i najdłuższy czas, błędy) i przebieg w czasie w czasie lokalnym przeglądarki.

    ``tz_offset``: minuty jak ``Date.getTimezoneOffset()`` (dla Polski zimą -60)."""
    where = f.where()
    row = (await s.execute(select(*_aggregates()).where(*where))).one()
    errors = int(
        await s.scalar(
            select(func.count()).select_from(AiUsage).where(*where, AiUsage.status.in_(FAILED))
        )
        or 0
    )
    priced = int(
        await s.scalar(
            select(func.count()).select_from(AiUsage).where(*where, AiUsage.cost_usd.is_not(None))
        )
        or 0
    )
    shift = timedelta(minutes=-max(-840, min(840, tz_offset)))
    unit = unit_for(f.since, f.until)
    buckets: dict[str, dict[str, Any]] = {}
    first: datetime | None = None
    points = await s.execute(
        select(AiUsage.created_at, AiUsage.tokens, AiUsage.cost_usd).where(*where)
    )
    for created, tokens, cost in points:
        local = _floor(created + shift, unit)
        first = local if first is None or local < first else first
        b = buckets.setdefault(_label(local, unit), {"calls": 0, "tokens": 0, "cost_usd": 0.0})
        b["calls"] += 1
        b["tokens"] += int(tokens or 0)
        b["cost_usd"] += float(cost or 0)
    start = _floor(f.since + shift, unit) if f.since else first
    end = _floor((f.until or datetime.now(start.tzinfo if start else None)) + shift, unit)
    series: list[dict[str, Any]] = []
    cursor = start
    while cursor is not None and cursor <= end and len(series) < MAX_BUCKETS:
        key = _label(cursor, unit)
        b = buckets.get(key, {"calls": 0, "tokens": 0, "cost_usd": 0.0})
        series.append({"at": key, **b, "cost_usd": round(b["cost_usd"], 6)})
        cursor = _next(cursor, unit)
    return {
        **_numbers(row),
        "errors": errors,
        "priced_calls": priced,
        "unit": unit,
        "series": series,
    }


def _group_column(by: GroupBy) -> Any:
    return {
        "process": AiUsage.process_id,
        "agent": AiUsage.agent_id,
        "user": AiUsage.owner_id,
        "model": AiUsage.model,
        "source": AiUsage.source,
    }[by]


async def _names(s: AsyncSession, kind: str, ids: set[str]) -> dict[str, str]:
    ids.discard("")
    if not ids:
        return {}
    spec = {
        "process": ("processes", "name"),
        "agent": ("agents", "name"),
        "user": ("users", "display_name"),
    }[kind]
    rows: Any = await s.execute(
        select(column("id"), column(spec[1]))
        .select_from(table(spec[0]))
        .where(column("id").in_(ids))
    )
    out = {str(r[0]): str(r[1]) for r in rows.all()}
    if kind == "process":  # proces usunięty: nazwa z ostatniego przebiegu
        missing = ids - out.keys()
        if missing:
            found: Any = await s.execute(
                select(column("process_id"), func.max(column("name")))
                .select_from(table("process_runs"))
                .where(column("process_id").in_(missing))
                .group_by(column("process_id"))
            )
            out.update({str(r[0]): str(r[1]) for r in found.all()})
    return out


async def groups(
    s: AsyncSession,
    f: Filters,
    by: GroupBy,
    sort: str = "cost",
    desc: bool = True,
    limit: int = 25,
    offset: int = 0,
) -> dict[str, Any]:
    """Zużycie zgrupowane po procesie, agencie, użytkowniku, modelu albo źródle. Wywołania bez procesu (albo bez
    agenta) nie tworzą grupy w widoku procesu (agenta)."""
    key = _group_column(by)
    where = f.where()
    if by in ("process", "agent"):
        where.append(key.is_not(None))
    base = select(key.label("key"), *_aggregates()).where(*where).group_by(key)
    total = int(await s.scalar(select(func.count()).select_from(base.subquery())) or 0)
    order_col: Any = {
        "cost": func.coalesce(func.sum(AiUsage.cost_usd), 0),
        "tokens": func.sum(AiUsage.tokens),
        "calls": func.count(),
        "avg_ms": func.coalesce(func.avg(AiUsage.duration_ms), 0),
        "max_ms": func.coalesce(func.max(AiUsage.duration_ms), 0),
    }.get(sort, func.count())
    stmt = base.order_by(order_col.desc() if desc else order_col.asc(), key).limit(limit)
    rows = list((await s.execute(stmt.offset(offset))).all())
    names = (
        await _names(s, by, {str(r.key) for r in rows if r.key})
        if by in ("process", "agent", "user")
        else {}
    )
    items = [
        {
            "key": r.key,
            "name": names.get(str(r.key)) if r.key else None,
            **_numbers(r),
            "last_at": r.last_at,
        }
        for r in rows
    ]
    return {"items": items, "total": total}


async def calls(
    s: AsyncSession,
    f: Filters,
    sort: str = "created",
    desc: bool = True,
    limit: int = 25,
    offset: int = 0,
) -> dict[str, Any]:
    """Pojedyncze wywołania z nazwami i odnośnikiem do przebiegu procesu, rozmowy albo przebiegu agenta."""
    where = f.where()
    total = int(await s.scalar(select(func.count()).select_from(AiUsage).where(*where)) or 0)
    col: Any = {
        "cost": func.coalesce(AiUsage.cost_usd, 0),
        "tokens": AiUsage.tokens,
        "duration": func.coalesce(AiUsage.duration_ms, 0),
        "turns": func.coalesce(AiUsage.num_turns, 0),
    }.get(sort, AiUsage.created_at)
    stmt = (
        select(AiUsage)
        .where(*where)
        .order_by(col.desc() if desc else col.asc(), AiUsage.created_at.desc(), AiUsage.id)
        .limit(limit)
        .offset(offset)
    )
    rows = list(await s.scalars(stmt))
    processes = await _names(s, "process", {r.process_id for r in rows if r.process_id})
    agents_ = await _names(s, "agent", {r.agent_id for r in rows if r.agent_id})
    users = await _names(s, "user", {r.owner_id for r in rows if r.owner_id})
    return {
        "items": [
            {
                "id": r.id,
                "source": r.source,
                "kind": r.kind,
                "status": r.status,
                "runtime": r.runtime,
                "model": r.model,
                "agent_id": r.agent_id,
                "agent_name": agents_.get(r.agent_id or ""),
                "user_id": r.owner_id,
                "user_name": users.get(r.owner_id or ""),
                "process_id": r.process_id,
                "process_name": processes.get(r.process_id or ""),
                "process_run_id": r.process_run_id,
                "conversation_id": r.conversation_id,
                "run_id": r.run_id,
                "input_tokens": r.input_tokens,
                "output_tokens": r.output_tokens,
                "cache_read_tokens": r.cache_read_tokens,
                "cache_write_tokens": r.cache_write_tokens,
                "tokens": r.tokens,
                "cost_usd": r.cost_usd,
                "num_turns": r.num_turns,
                "duration_ms": r.duration_ms,
                "created_at": r.created_at,
                "link": link_of(r),
            }
            for r in rows
        ],
        "total": total,
    }


def link_of(r: AiUsage) -> str | None:
    """Dokąd prowadzi wiersz: przebieg procesu, rozmowa albo podgląd przebiegu agenta."""
    if r.process_run_id:
        return f"/runs/{r.process_run_id}"
    if r.conversation_id and r.agent_id:
        return f"/agents/{r.agent_id}/chat/{r.conversation_id}"
    if r.run_id:
        return f"/live/run/{r.run_id}"
    return None


async def models(s: AsyncSession) -> list[str]:
    """Modele, które pojawiły się w zużyciu (do filtra)."""
    rows = await s.scalars(
        select(AiUsage.model).where(AiUsage.model.is_not(None)).distinct().order_by(AiUsage.model)
    )
    return [str(m) for m in rows]
