# SPDX-License-Identifier: LicenseRef-ABPM
"""Sprzątanie dysku: stare katalogi przebiegów (``runs/``) i domy usuniętych agentów (``agents/``).

Katalog przebiegu znika dopiero, gdy żaden przebieg z tym katalogiem nie trwa ani nie był uruchomiony w oknie
``run_retention_days``. Katalogi rozmów (czyści je moduł rozmów) i przebiegów procesów, które jeszcze trwają,
zostają zawsze. Dom agenta znika, gdy agenta nie ma w bazie od co najmniej doby."""

from __future__ import annotations

import asyncio
import logging
import shutil
import time
from datetime import timedelta
from pathlib import Path

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.db import utcnow
from modules.agents.models import Agent
from modules.chat.models import Conversation
from modules.engine.models import ProcessRun
from modules.runtime.models import AgentRun

log = logging.getLogger(__name__)

ACTIVE_RUN = ("queued", "running")
ENDED_PROCESS = ("succeeded", "failed", "cancelled")
ORPHAN_GRACE_S = 24 * 3600
ID_LEN = 36


def _old_dirs(root: Path, older_than: float) -> list[Path]:
    if not root.is_dir():
        return []
    return [
        p
        for p in root.iterdir()
        if p.is_dir() and not p.name.startswith(("_", ".")) and p.stat().st_mtime < older_than
    ]


async def prune_runs(s: AsyncSession, runs_dir: Path, days: int) -> list[str]:
    """Usuwa katalogi przebiegów nieużywane od ``days`` dni. Zwraca nazwy usuniętych."""
    if days <= 0:
        return []
    cutoff = utcnow() - timedelta(days=days)
    removed: list[str] = []
    for path in await asyncio.to_thread(_old_dirs, runs_dir, time.time() - days * 86400):
        name = path.name
        if await s.get(Conversation, name) is not None:
            continue
        process = await s.get(ProcessRun, name[:ID_LEN])
        if process is not None and process.status not in ENDED_PROCESS:
            continue
        recent = await s.scalar(
            select(AgentRun.id)
            .where(
                AgentRun.workdir == name,
                or_(
                    AgentRun.status.in_(ACTIVE_RUN),
                    AgentRun.created_at >= cutoff,
                    AgentRun.finished_at >= cutoff,
                ),
            )
            .limit(1)
        )
        if recent is not None:
            continue
        await asyncio.to_thread(shutil.rmtree, path, True)
        removed.append(name)
    return removed


async def prune_agent_homes(s: AsyncSession, agents_dir: Path) -> list[str]:
    """Usuwa domy agentów, których nie ma już w bazie (pliki zostają dobę po usunięciu agenta)."""
    removed: list[str] = []
    for path in await asyncio.to_thread(_old_dirs, agents_dir, time.time() - ORPHAN_GRACE_S):
        if len(path.name) != ID_LEN or await s.get(Agent, path.name) is not None:
            continue
        await asyncio.to_thread(shutil.rmtree, path, True)
        removed.append(path.name)
    return removed


async def prune(sessionmaker: async_sessionmaker[AsyncSession], settings: Settings) -> int:
    data_dir = Path(settings.data_dir)
    async with sessionmaker() as s:
        runs = await prune_runs(s, data_dir / "runs", settings.run_retention_days)
        homes = await prune_agent_homes(s, data_dir / "agents")
    if runs or homes:
        log.info("Usunięto stare katalogi: przebiegi %d, domy agentów %d", len(runs), len(homes))
    return len(runs) + len(homes)


async def prune_loop(sessionmaker: async_sessionmaker[AsyncSession], settings: Settings) -> None:
    """Raz na sześć godzin sprząta dysk (tylko węzeł prowadzący pracę w tle)."""
    while True:
        try:
            await prune(sessionmaker, settings)
        except Exception:
            log.exception("Sprzątanie katalogów przebiegów zawiodło")
        await asyncio.sleep(6 * 3600)
