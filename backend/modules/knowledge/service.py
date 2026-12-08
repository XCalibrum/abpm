# SPDX-License-Identifier: LicenseRef-ABPM
"""Pamięć agentów (start: wyszukiwanie słów kluczowych; wektory — druga faza modułu, ADR D5).

Wszystko, co trafia do pamięci, przechodzi przez ``redact`` (sekrety), a dla agenta z opcją „anonimizuj” także
przez anonimizator (A13). Agent „zapominalski” nie zapisuje niczego i nie dostaje narzędzi pamięci.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import NotFound
from app.core.redaction import redact_text
from modules import agents, anonymizer, mcp_gateway
from modules.agents import AgentSpec
from modules.knowledge.models import MemoryItem
from modules.knowledge.store import decode_cursor, encode_cursor, get_store
from modules.runtime import AgentRun, PostRunHook, RunContext

MEMORY_TOOLS = ("memory_search", "memory_save")
MAX_TEXT = 8000
MAX_CANDIDATES = 500
_WORD = re.compile(r"[\wąćęłńóśźż]{2,}", re.IGNORECASE)


def tools_for(spec: AgentSpec) -> list[str]:
    """Narzędzia MCP pamięci dla agenta (zapominalski — żadnych)."""
    return list(MEMORY_TOOLS) if spec.memory_mode == "remember" else []


def _clean(text: str, anonymize: bool) -> str:
    out = redact_text(text.strip())
    return anonymizer.anonymize(out) if anonymize else out


async def remember(
    s: AsyncSession,
    *,
    agent_id: str,
    owner_id: str,
    text: str,
    title: str = "",
    kind: str = "note",
    run_id: str | None = None,
    anonymize: bool = False,
) -> MemoryItem:
    body = _clean(text, anonymize)[:MAX_TEXT]
    head = _clean(title or body.splitlines()[0] if body else "", anonymize)[:200] or "Notatka"
    item = MemoryItem(
        agent_id=agent_id, owner_id=owner_id, run_id=run_id, kind=kind, title=head, text=body
    )
    s.add(item)
    await s.flush()
    await get_store().index(s, item.id, agent_id, head, body)
    return item


def _stems(query: str) -> list[str]:
    """Słowa zapytania skrócone do 5 znaków — prosty „stemming”, by odmiany pasowały do siebie."""
    return list(dict.fromkeys(w.lower()[:5] for w in _WORD.findall(query)))


def _score(item: MemoryItem, stems: list[str]) -> int:
    title, text = item.title.lower(), item.text.lower()
    return sum(3 * (st in title) + min(text.count(st), 5) for st in stems)


async def search(s: AsyncSession, agent_id: str, query: str, limit: int = 5) -> list[MemoryItem]:
    limit = max(1, min(limit, 20))
    ids = await get_store().match_ids(s, agent_id, query, limit)
    if ids is not None:  # indeks FTS: kolejność wg trafności
        if not ids:
            return []
        rows = {
            it.id: it
            for it in await s.scalars(
                select(MemoryItem).where(MemoryItem.agent_id == agent_id, MemoryItem.id.in_(ids))
            )
        }
        return [rows[i] for i in ids if i in rows]
    stems = _stems(query)
    if not stems:
        return []
    rows_ = await s.scalars(
        select(MemoryItem)
        .where(MemoryItem.agent_id == agent_id)
        .order_by(MemoryItem.created_at.desc())
        .limit(MAX_CANDIDATES)
    )
    scored = [(sc, it) for it in rows_ if (sc := _score(it, stems)) > 0]
    scored.sort(key=lambda p: (p[0], p[1].created_at), reverse=True)
    return [it for _, it in scored[:limit]]


MAX_PAGE = 100
MAX_MATCHES = 1000


async def list_items(
    s: AsyncSession,
    agent_id: str,
    *,
    query: str = "",
    limit: int = 30,
    cursor: str | None = None,
) -> tuple[list[MemoryItem], int, str | None]:
    """Strona wpisów (najnowsze pierwsze, klucz ``created_at + id``): ``(items, total, next_cursor)``."""
    limit = max(1, min(limit, MAX_PAGE))
    where = [MemoryItem.agent_id == agent_id]
    if query.strip():
        ids = await get_store().match_ids(s, agent_id, query, MAX_MATCHES)
        if ids is not None:
            where.append(MemoryItem.id.in_(ids))
        else:
            like = f"%{query.strip().lower()}%"
            where.append(
                func.lower(MemoryItem.title).like(like) | func.lower(MemoryItem.text).like(like)
            )
    total = await s.scalar(select(func.count()).select_from(MemoryItem).where(*where)) or 0
    page_where = list(where)
    if cursor and (pos := decode_cursor(cursor)):
        ts, last_id = pos
        page_where.append(
            or_(
                MemoryItem.created_at < ts,
                and_(MemoryItem.created_at == ts, MemoryItem.id < last_id),
            )
        )
    rows = list(
        await s.scalars(
            select(MemoryItem)
            .where(*page_where)
            .order_by(MemoryItem.created_at.desc(), MemoryItem.id.desc())
            .limit(limit + 1)
        )
    )
    more = len(rows) > limit
    rows = rows[:limit]
    return rows, total, encode_cursor(rows[-1].created_at, rows[-1].id) if more else None


async def delete_item(s: AsyncSession, agent_id: str, item_id: str) -> None:
    item = await s.get(MemoryItem, item_id)
    if item is None or item.agent_id != agent_id:
        raise NotFound("wpis pamięci", item_id)
    await s.delete(item)
    await get_store().remove(s, item_id)


async def clear(s: AsyncSession, agent_id: str) -> int:
    await get_store().remove_agent(s, agent_id)
    result = await s.execute(delete(MemoryItem).where(MemoryItem.agent_id == agent_id))
    return int(getattr(result, "rowcount", 0) or 0)


def to_dict(item: MemoryItem) -> dict[str, Any]:
    created: datetime = item.created_at
    return {
        "id": item.id,
        "agent_id": item.agent_id,
        "run_id": item.run_id,
        "kind": item.kind,
        "title": item.title,
        "text": item.text,
        "created_at": created.isoformat(),
    }


def collector(sessionmaker: async_sessionmaker[AsyncSession]) -> PostRunHook:
    """Hak ``RunManager.post_run``: po udanym zadaniu agent „pamiętający” zapisuje, co robił i jak to rozwiązał."""

    async def collect(ctx: RunContext) -> None:
        if ctx.status != "succeeded" or not ctx.result_text.strip():
            return
        async with sessionmaker() as s:
            run = await s.get(AgentRun, ctx.run_id)
            if run is None:
                return
            spec = await agents.get_version(s, run.agent_id, run.agent_version)
            if spec.memory_mode != "remember":
                return
            already = await s.scalar(
                select(func.count()).select_from(MemoryItem).where(MemoryItem.run_id == run.id)
            )
            if already:
                return
            first = run.prompt.strip().splitlines()[0] if run.prompt.strip() else ""
            await remember(
                s,
                agent_id=run.agent_id,
                owner_id=ctx.owner_id,
                title=first[:120],
                text=f"Zadanie: {run.prompt.strip()}\n\nWynik: {ctx.result_text.strip()}",
                kind="run",
                run_id=run.id,
                anonymize=spec.anonymize,
            )
            await s.commit()

    return collect


def format_hits(items: list[MemoryItem]) -> str:
    if not items:
        return "Brak pasujących wpisów w pamięci."
    return "\n\n".join(f"[{it.created_at:%Y-%m-%d}] {it.title}\n{it.text[:1500]}" for it in items)


def builtins(sessionmaker: async_sessionmaker[AsyncSession]) -> dict[str, mcp_gateway.BuiltinTool]:
    """Narzędzia MCP pamięci (``memory_search``, ``memory_save``) — rejestrowane w ``app/wiring.py``."""

    async def search_tool(grant: mcp_gateway.Grant, args: dict[str, Any]) -> str:
        if not grant.agent_id:
            return "Brak agenta w przepustce."
        async with sessionmaker() as s:
            hits = await search(
                s, grant.agent_id, str(args.get("query", "")), int(args.get("limit", 5))
            )
            return format_hits(hits)

    async def save_tool(grant: mcp_gateway.Grant, args: dict[str, Any]) -> str:
        text = str(args.get("text", "")).strip()
        if not grant.agent_id or not text:
            return "Podaj treść do zapamiętania."
        async with sessionmaker() as s:
            agent = await agents.get(s, grant.agent_id)
            spec = AgentSpec.model_validate(agent.spec)
            if spec.memory_mode != "remember":
                return "Ten agent nie zapisuje pamięci."
            await remember(
                s,
                agent_id=agent.id,
                owner_id=agent.owner_id,
                text=text,
                title=str(args.get("title", "")),
                run_id=grant.run_id,
                anonymize=spec.anonymize,
            )
            await s.commit()
        return "Zapamiętano."

    return {
        "memory_search": mcp_gateway.BuiltinTool(
            name="memory_search",
            description="Przeszukaj pamięć z poprzednich zadań tego agenta (słowa kluczowe). Użyj przed rozpoczęciem pracy.",
            input_schema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Czego szukasz"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 20},
                },
                "required": ["query"],
            },
            handler=search_tool,
        ),
        "memory_save": mcp_gateway.BuiltinTool(
            name="memory_save",
            description="Zapamiętaj ważny wniosek, decyzję albo rozwiązanie problemu na przyszłe zadania.",
            input_schema={
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "Co zapamiętać"},
                    "title": {"type": "string", "description": "Krótki tytuł"},
                },
                "required": ["text"],
            },
            handler=save_tool,
            read_only=False,
        ),
    }
