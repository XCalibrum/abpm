# SPDX-License-Identifier: LicenseRef-ABPM
"""Pętla wyboru lidera pracy w tle w klastrze (``ABPM_NODE_ROLE=auto``, ADR-005).

Węzeł, który trzyma dzierżawę ``background`` w bazie, uruchamia zegary silnika, wyzwalaczy, indeksów i czyszczenia.
Gdy go zabraknie (dzierżawa wygasa po ``LEASE_SECONDS``), pracę przejmuje inny węzeł. Węzeł, który dzierżawę
traci (np. długa przerwa w łączności z bazą), zatrzymuje pracę w tle, zanim następca ją zacznie.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from app import database_move
from app.api.internal import start_background, stop_background
from app.core import nodes
from app.core.config import Settings

log = logging.getLogger("abpm.leader")


async def leader_loop(app_state: Any, settings: Settings, on_elected: Any = None) -> None:
    c = app_state.container
    elected_once = False
    while True:
        if database_move.paused(app_state):  # przenoszenie bazy: nikt nie prowadzi pracy w tle
            await asyncio.sleep(1)
            continue
        try:
            leader = await nodes.try_acquire(c.db.sessionmaker)
        except Exception:
            # baza chwilowo niedostępna: nie wiemy, czy dzierżawa trwa, więc bezpieczniej przestać
            log.warning("Nie udało się odnowić dzierżawy lidera", exc_info=True)
            leader = False
        running = getattr(app_state, "ticker", None) is not None
        if leader and not running:
            log.info("Węzeł %s przejmuje pracę w tle", nodes.NODE_ID)
            if on_elected is not None and not elected_once:
                await on_elected()
                elected_once = True
            await start_background(app_state)
        elif not leader and running:
            log.warning("Węzeł %s oddaje pracę w tle", nodes.NODE_ID)
            await asyncio.gather(*stop_background(app_state), return_exceptions=True)
        await asyncio.sleep(nodes.RENEW_SECONDS)
