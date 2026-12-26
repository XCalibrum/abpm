# SPDX-License-Identifier: LicenseRef-ABPM
"""Przepustki MCP: token dla jednego uruchomienia agenta z listą dozwolonych narzędzi.

Token trafia do Claude CLI w ``--mcp-config`` (nagłówek ``Authorization: Bearer``); w bazie
jest tylko jego skrót SHA-256. Przepustka wygasa i można ją unieważnić po zakończeniu uruchomienia.
"""

from __future__ import annotations

import hashlib
import re
import secrets
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from modules.mcp_gateway.catalog import ToolRef
from modules.mcp_gateway.models import McpGrant

DEFAULT_TTL = timedelta(hours=4)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass(frozen=True)
class Grant:
    id: str
    run_id: str | None
    agent_id: str | None
    user_id: str | None
    tools: frozenset[ToolRef]
    builtins: frozenset[str]
    #: wyniki narzędzi dostają numery (krok „Wynik z dowodem”)
    numbered: bool = False


async def issue(
    s: AsyncSession,
    *,
    tools: list[ToolRef],
    builtins: list[str] | None = None,
    run_id: str | None = None,
    agent_id: str | None = None,
    user_id: str | None = None,
    ttl: timedelta = DEFAULT_TTL,
    number_from: int | None = None,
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
            result_no=number_from,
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
        numbered=row.result_no is not None,
    )


#: dopisek przed treścią wyniku: ``[t3]`` w osobnej linii. Część wykonawców dokłada przed nim własny nagłówek
_NUMBER = re.compile(r"^\[(t\d{1,9})\][ \t]*(?:\n+|\Z)", re.MULTILINE)
_NUMBER_WITHIN = 300


async def next_number(s: AsyncSession, grant_id: str) -> str:
    """Kolejny numer wyniku narzędzia. Jeden zapis z powrotem, więc równoległe wywołania nie dostaną tego samego."""
    number = await s.scalar(
        update(McpGrant)
        .where(McpGrant.id == grant_id)
        .values(result_no=func.coalesce(McpGrant.result_no, 0) + 1)
        .returning(McpGrant.result_no)
        .execution_options(synchronize_session=False)
    )
    await s.commit()
    return f"t{number}"


async def last_number(s: AsyncSession, run_ids: list[str]) -> int:
    """Ostatni numer nadany w podanych przebiegach: następna tura tej samej sesji liczy dalej."""
    found = await s.scalar(
        select(func.max(McpGrant.result_no)).where(McpGrant.run_id.in_(run_ids or [""]))
    )
    return int(found or 0)


def split_number(text: str) -> tuple[str, str]:
    """``(numer, treść)`` z wyniku narzędzia widzianego przez agenta. Bez numeru: pusty numer i cała treść."""
    m = _NUMBER.search(text, 0, _NUMBER_WITHIN)
    return (m[1], text[: m.start()] + text[m.end() :].lstrip("\n")) if m else ("", text)


async def revoke_run(s: AsyncSession, run_id: str) -> int:
    rows = list(await s.scalars(select(McpGrant).where(McpGrant.run_id == run_id)))
    now = utcnow()
    for row in rows:
        row.revoked_at = row.revoked_at or now
    return len(rows)
