# SPDX-License-Identifier: LicenseRef-ABPM
"""Przepustki MCP: token dla jednego uruchomienia agenta z listą dozwolonych narzędzi.

Token trafia do Claude CLI w ``--mcp-config`` (nagłówek ``Authorization: Bearer``); w bazie
jest tylko jego skrót SHA-256. Przepustka wygasa i można ją unieważnić po zakończeniu uruchomienia.
"""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from modules.mcp_gateway.catalog import ToolRef
from modules.mcp_gateway.models import McpGrant

DEFAULT_TTL = timedelta(hours=4)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


#: ``Grant.id`` przy wykonaniu usunięcia, które zatwierdził człowiek (A46): narzędzie działa jego prawami
DECIDED_GRANT = "delete-decision"


@dataclass(frozen=True)
class Grant:
    id: str
    run_id: str | None
    agent_id: str | None
    user_id: str | None
    tools: frozenset[ToolRef]
    builtins: frozenset[str]


async def issue(
    s: AsyncSession,
    *,
    tools: list[ToolRef],
    builtins: list[str] | None = None,
    run_id: str | None = None,
    agent_id: str | None = None,
    user_id: str | None = None,
    ttl: timedelta = DEFAULT_TTL,
) -> str:
    """Tworzy przepustkę i zwraca token (jedyny raz w jawnej postaci). Commit — po stronie wołającego."""
    token = "abpm_" + secrets.token_urlsafe(32)
    s.add(
        McpGrant(
            token_hash=_hash(token),
            run_id=run_id,
            agent_id=agent_id,
            user_id=user_id,
            tools=[t.to_dict() for t in tools],
            builtins=list(builtins or []),
            expires_at=utcnow() + ttl,
        )
    )
    await s.flush()
    return token


async def verify(s: AsyncSession, token: str) -> Grant | None:
    row = await s.scalar(select(McpGrant).where(McpGrant.token_hash == _hash(token)))
    if row is None or row.revoked_at is not None or row.expires_at <= utcnow():
        return None
    refs = frozenset(r for r in (ToolRef.parse(x) for x in row.tools) if r is not None)
    return Grant(
        id=row.id,
        run_id=row.run_id,
        agent_id=row.agent_id,
        user_id=row.user_id,
        tools=refs,
        builtins=frozenset(str(b) for b in row.builtins),
    )


async def revoke_run(s: AsyncSession, run_id: str) -> int:
    rows = list(await s.scalars(select(McpGrant).where(McpGrant.run_id == run_id)))
    now = utcnow()
    for row in rows:
        row.revoked_at = row.revoked_at or now
    return len(rows)
