# SPDX-License-Identifier: LicenseRef-ABPM
"""Limity tokenów: liczenie zużycia w oknie dnia albo miesiąca (UTC) i odmowa startu po przekroczeniu.

Dwa zakresy. ``user``: uruchomienia i krótkie zapytania danego użytkownika (wiersz bez ``user_id`` to limit domyślny
każdego, wiersz użytkownika o tym samym wykonawcy i okresie go zastępuje). ``system``: praca systemowa razem, czyli
asystent napraw i Doktor (``repair``) oraz wywołania bez właściciela, np. agent systemowy źródeł wiedzy.
``runtime`` puste liczy wszystkich wykonawców (CLI) razem.

Zużycie pochodzi z ``ai_usage``: jeden wiersz na przebieg agenta albo krótkie zapytanie. Wiersz zostaje po usunięciu
przebiegu z historii, bo tokeny zostały wydane i usuwanie historii nie może odnawiać limitu.
Globalny wyłącznik to ustawienie ``runtime.limits_enabled``.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.core.errors import DomainError
from modules import settings
from modules.runtime.models import AiUsage, TokenLimit

SYSTEM_KINDS = ("repair",)
PERIODS = ("day", "month")
SCOPES = ("user", "system")
RUNTIMES = ("claude-cli", "copilot-cli", "cursor-cli", "openai-compatible")
PERIOD_NAMES = {"day": "dobowy", "month": "miesięczny"}


class LimitExceeded(DomainError):
    """Zużycie osiągnęło limit. Treść jest dla człowieka i mówi, co dalej."""

    def __init__(self, message: str) -> None:
        super().__init__("limits.exceeded", message, status_code=429)


def scope_of(kind: str, owner_id: str | None) -> str:
    """Zakres limitu pracy: systemowa (rodzaj systemowy albo brak właściciela) lub użytkownika."""
    return "system" if kind in SYSTEM_KINDS or owner_id is None else "user"


def count_tokens(usage: dict[str, Any] | None) -> int:
    """Tokeny do limitu: wejście, wyjście i zapis pamięci podręcznej (odczyt z cache nie liczy się)."""
    if not usage:
        return 0
    total = 0
    for key in ("input_tokens", "output_tokens", "cache_creation_input_tokens"):
        value = usage.get(key)
        if isinstance(value, int | float) and value > 0:
            total += int(value)
    return total


def window_start(period: str, now: datetime | None = None) -> datetime:
    now = now or utcnow()
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return day.replace(day=1) if period == "month" else day


async def used(
    s: AsyncSession,
    *,
    scope: str,
    user_id: str | None,
    runtime: str | None,
    period: str,
    now: datetime | None = None,
) -> int:
    # te same liczniki co ``count_tokens``: ``AiUsage.tokens`` obejmuje też odczyt z cache, więc się nie nadaje
    spent = AiUsage.input_tokens + AiUsage.output_tokens + AiUsage.cache_write_tokens
    stmt = select(func.coalesce(func.sum(spent), 0)).where(
        AiUsage.created_at >= window_start(period, now)
    )
    if scope == "system":
        stmt = stmt.where(AiUsage.kind.in_(SYSTEM_KINDS) | AiUsage.owner_id.is_(None))
    else:
        stmt = stmt.where(AiUsage.kind.not_in(SYSTEM_KINDS), AiUsage.owner_id == user_id)
    if runtime:
        stmt = stmt.where(AiUsage.runtime == runtime)
    return int(await s.scalar(stmt) or 0)


async def effective(s: AsyncSession, *, scope: str, user_id: str | None) -> list[TokenLimit]:
    """Limity obowiązujące użytkownika (albo agentów systemowych), z zastąpieniem domyślnych własnymi."""
    stmt = select(TokenLimit).where(TokenLimit.scope == scope)
    if scope == "user":
        stmt = stmt.where((TokenLimit.user_id == user_id) | TokenLimit.user_id.is_(None))
    rows = list(await s.scalars(stmt.order_by(TokenLimit.created_at)))
    chosen: dict[tuple[str | None, str], TokenLimit] = {}
    for row in rows:  # wiersz użytkownika przesłania domyślny o tym samym wykonawcy i okresie
        key = (row.runtime, row.period)
        if key not in chosen or row.user_id is not None:
            chosen[key] = row
    return list(chosen.values())


async def enabled(s: AsyncSession) -> bool:
    return bool(await settings.get_value(s, settings.LIMITS_ENABLED))


async def status_for(s: AsyncSession, *, scope: str, user_id: str | None) -> list[dict[str, Any]]:
    """Limity z bieżącym zużyciem (do widoku „ile mi zostało” i do sprawdzania przy starcie)."""
    out = []
    for lim in await effective(s, scope=scope, user_id=user_id):
        spent = await used(s, scope=scope, user_id=user_id, runtime=lim.runtime, period=lim.period)
        out.append(
            {
                "id": lim.id,
                "runtime": lim.runtime,
                "period": lim.period,
                "max_tokens": lim.max_tokens,
                "used": spent,
                "remaining": max(lim.max_tokens - spent, 0),
                "inherited": lim.user_id is None and scope == "user",
            }
        )
    return out


def _fmt(n: int) -> str:
    return f"{n:,}".replace(",", " ")


async def ensure_within(
    s: AsyncSession, *, owner_id: str | None, kind: str, runtime: str | None
) -> None:
    """Odmawia startu uruchomienia albo krótkiego zapytania (``LimitExceeded``), gdy zużycie osiągnęło
    limit. Limit konkretnego wykonawcy dotyczy tylko jego."""
    if not await enabled(s):
        return
    scope = scope_of(kind, owner_id)
    for lim in await status_for(s, scope=scope, user_id=owner_id):
        if lim["runtime"] and runtime and lim["runtime"] != runtime:
            continue
        if lim["used"] >= lim["max_tokens"]:
            who = "Agenci systemowi wykorzystali" if scope == "system" else "Wykorzystano"
            raise LimitExceeded(
                f"{who} limit tokenów ({PERIOD_NAMES[lim['period']]}, "
                f"{_fmt(lim['used'])} z {_fmt(lim['max_tokens'])}"
                f"{', ' + lim['runtime'] if lim['runtime'] else ''}). "
                "Praca będzie możliwa po rozpoczęciu nowego okresu albo po zmianie limitu przez administratora."
            )
