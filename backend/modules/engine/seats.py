# SPDX-License-Identifier: LicenseRef-ABPM
"""Miejsca pracy przebiegów: ile naraz sięga do bazy w jednym węźle.

Po przestoju albo o okrągłej godzinie zegar budzi tysiące przebiegów naraz. Bez limitu wszystkie walczą o pulę
połączeń, czekają ponad jej limit czasu i kończą się błędem, więc nadmiar czeka w kolejce. Przebieg, który czeka
na agenta, oddaje miejsce (``released``), bo praca agenta trwa minuty.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator, Sequence
from contextvars import ContextVar, Token
from types import TracebackType

_SEAT: ContextVar[Seat | None] = ContextVar("engine_seat", default=None)


class Seat:
    """Miejsce jednego zadania przebiegu: po jednym wejściu do każdej z kolejek ``gates`` (w podanej kolejności)."""

    def __init__(self, gates: Sequence[asyncio.Semaphore]) -> None:
        self._gates = gates
        self._held: list[asyncio.Semaphore] = []
        self._token: Token[Seat | None] | None = None

    async def take(self) -> None:
        for gate in self._gates:
            await gate.acquire()
            self._held.append(gate)

    def leave(self) -> None:
        while self._held:
            self._held.pop().release()

    async def __aenter__(self) -> None:
        try:
            await self.take()
        except BaseException:
            self.leave()
            raise
        self._token = _SEAT.set(self)

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if self._token is not None:
            _SEAT.reset(self._token)
        self.leave()


@contextlib.asynccontextmanager
async def released() -> AsyncIterator[None]:
    """Na czas długiego czekania bez pracy na bazie oddaje miejsce. Po anulowaniu go nie odbiera, bo czekanie
    na miejsce wstrzymałoby zamykanie serwera."""
    seat = _SEAT.get()
    if seat is None:
        yield
        return
    seat.leave()
    try:
        yield
    except Exception:
        await seat.take()  # obsługa błędu kroku to znowu praca na bazie
        raise
    await seat.take()
