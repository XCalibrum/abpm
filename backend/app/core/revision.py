# SPDX-License-Identifier: LicenseRef-ABPM
"""Konflikt zapisu: wersja elementu to skrót jego treści, a ``base`` to wersja, na której pracował zapisujący.

Zapis z ``base`` jest odrzucany (409 ``<rodzaj>.stale``), gdy ktoś zmienił element w międzyczasie. Zapis tej samej
treści przechodzi, a zapis bez ``base`` (starsze wywołania) działa jak dawniej: wygrywa ostatni.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import begin_write
from app.core.errors import Conflict, NotFound


def revision(content: Any) -> str:
    """Skrót treści: ta sama treść daje tę samą wersję, a zmiany widoczności czy tagów jej nie ruszają."""
    text = json.dumps(content, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


@asynccontextmanager
async def guarded[M](
    s: AsyncSession,
    model: type[M],
    element_id: str,
    base: str | None,
    content: Callable[[M], Any],
    *,
    kind: str,
    what: str,
    subject: str,
) -> AsyncIterator[None]:
    """Obejmuje zapis elementu. ``content`` to ta część wiersza, którą zapis podmienia w całości.

    Sprawdzenie jest po zapisie (przed ``commit``), więc odrzucona zmiana przepada razem z transakcją, a zapis
    niczego niezmieniający przechodzi. Blokada zapisu nie wpuszcza drugiego zapisu pomiędzy.
    """
    if base is None:
        yield
        return
    await begin_write(s)
    row = await s.get(model, element_id, populate_existing=True, with_for_update=True)
    if row is None:
        raise NotFound(what, element_id)
    before = revision(content(row))
    yield
    if base != before and revision(content(row)) != before:
        raise Conflict(
            f"{kind}.stale",
            f"{subject} od czasu, gdy go wczytano. Wczytaj nową wersję albo zapisz mimo to.",
        )
