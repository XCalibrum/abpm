# SPDX-License-Identifier: LicenseRef-ABPM
"""Przebiegi próbne (bliźniak): praca w zamkniętym świecie, lista dozwolonych kroków i wirtualny zegar.

O tym, czy przebieg jest próbny, decyduje baza (``ProcessRun.world_id``), a nie kontekst wołającego. Światem zarządza
moduł ``twin`` przez port ``Worlds``. Bez portu, przy wyłączonej funkcji i po każdej odmowie próba się kończy: nic nie
przechodzi dalej ani ścieżką błędu, ani obsługą błędów.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import TYPE_CHECKING, Any, Protocol

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import world
from app.core.db import utcnow
from modules import human
from modules.engine.models import OPEN_STATUSES, ProcessRun, StepRun
from modules.processes import ProcessSpec, Step

log = logging.getLogger("abpm.engine")

#: kroki, które w bliźniaku działają bez wyjścia na zewnątrz. Nowy rodzaj kroku jest zamknięty, dopóki ktoś go tu
#: świadomie nie dopisze. ``service_call`` jest na liście, bo odmawia mu brama usług („nieznane w bliźniaku”)
WORLD_STEPS = frozenset(
    {
        "end",
        "wait",
        "manual",
        "review",
        "gate",
        "subprocess",
        "object_save",
        "object_read",
        "service_call",
        "script",
        "publish",
        "loop",
        "loop_end",
        "fork",
        "join",
    }
)
#: najwięcej kroków w jednym świecie: przy wirtualnym zegarze pętla z „Oczekiwaniem” kręciłaby się bez końca
MAX_WORLD_STEPS = 5000


class Worlds(Protocol):
    """Port do modułu ``twin``. Każda metoda ma własną transakcję."""

    async def enter(self, world_id: str) -> world.World:
        """Świat gotowy do pracy. Wyłączona funkcja, brak świata i świat zamknięty to ``WorldClosed``."""
        ...

    async def refuse(self, world_id: str, refusal: dict[str, str]) -> None:
        """Świat kończy się odmową. Pierwszy powód zostaje."""
        ...

    async def advance(self, world_id: str, since: datetime, to: datetime) -> bool:
        """Przesuwa zegar z ``since`` na ``to``. ``False``: ktoś przesunął go wcześniej."""
        ...

    async def finish(self, world_id: str) -> None: ...

    async def unsettled(self) -> list[str]:
        """Otwarte światy, do sprawdzenia po restarcie."""
        ...


def step_problem(spec: ProcessSpec, step: Step) -> str:
    """Dlaczego krok nie zadziała w bliźniaku. Pusty tekst: zadziała."""
    title = f"Krok „{step.title}”"
    if step.kind == "service_call":
        return f"{title}: wywołanie usługi jest nieznane w bliźniaku."
    # bramkę bez warunków z danych i warunki słowne gałęzi rozstrzyga agent
    ways = spec.outgoing(step.id, "next")
    word_gate = step.kind == "gate" and not any(e.when for e in ways)
    word_fork = step.kind == "fork" and any(e.condition for e in ways)
    if step.kind == "task" or word_gate or word_fork:
        return (
            f"{title}: krok agenta nie działa w bliźniaku, bo wykonawca AI ma wyjście na zewnątrz."
        )
    if step.kind not in WORLD_STEPS:
        return f"{title}: ten rodzaj kroku nie działa w bliźniaku."
    if step.kind == "fork" and step.transaction:
        return f"{title}: transakcja na rozgałęzieniu nie działa w bliźniaku."
    return ""  # pola i parametry od AI zatrzymuje dopiero ``RunManager.complete``, bo nie zawsze pytają model


class Twin:
    """Część silnika (``Engine``) odpowiedzialna za przebiegi próbne."""

    #: wpinany w ``app/wiring.py``. Bez niego przebieg próbny kończy się odmową
    worlds: Worlds | None = None

    if TYPE_CHECKING:  # dostarcza ``Engine``
        sessionmaker: async_sessionmaker[AsyncSession]
        #: ile przebiegów świata prowadzi ten węzeł (razem z powiadomieniem przebiegu nadrzędnego)
        _world_drives: dict[str, int]

        async def _drive_run(self, run_id: str) -> None: ...
        async def _dispatch(self, run_id: str, spec: ProcessSpec, step: Step) -> bool: ...
        async def _finish(
            self,
            s: AsyncSession,
            run: ProcessRun,
            status: str,
            error: str | None = None,
            actor_id: str | None = None,
        ) -> None: ...
        def spawn(self, run_id: str) -> None: ...

    async def _world_of(self, run_id: str) -> str | None:
        async with self.sessionmaker() as s:
            return await s.scalar(select(ProcessRun.world_id).where(ProcessRun.id == run_id))

    async def _enter_world(self, world_id: str) -> world.World:
        """Świat przebiegu. Gdy nie da się wejść, zwraca świat z odmową (kroki się nie wykonają)."""
        refusal = {
            "code": world.CLOSED,
            "door": "world",
            "message": "Bliźniak nie jest dostępny w tej instalacji.",
        }
        try:
            if self.worlds is not None:
                return await self.worlds.enter(world_id)
        except world.WorldClosed as exc:
            refusal = {"code": exc.code, "door": "world", "message": exc.message}
        except Exception:
            log.exception("Nie udało się wejść do świata %s", world_id)
            refusal["message"] = "Nie udało się otworzyć świata próby."
        return world.World(world_id, utcnow(), [refusal])

    async def _drive_in_world(self, run_id: str, world_id: str) -> None:
        self._world_drives[world_id] = self._world_drives.get(world_id, 0) + 1
        try:
            with world.entered(await self._enter_world(world_id)) as here:
                assert here is not None
                if not here.refused:
                    await self._drive_run(run_id)
                if here.refused:
                    await self.close_world(here)
        finally:
            left = self._world_drives.pop(world_id) - 1
            if left:
                self._world_drives[world_id] = left
        await self.settle_world(world_id)

    async def _advance_in_world(
        self, run_id: str, spec: ProcessSpec, step: Step, here: world.World
    ) -> bool:
        """Jeden ruch przebiegu próbnego. Odmowa kończy ruch także wtedy, gdy krok złapał wyjątek i poszedł dalej."""
        try:
            if not here.refused:
                await self._check_step(spec, step, here)
                return await self._dispatch(run_id, spec, step) and not here.refused
        except world.WorldClosed:
            pass  # powód jest w ``here.refused``
        return False

    async def _check_step(self, spec: ProcessSpec, step: Step, here: world.World) -> None:
        # usługi odmawia brama, więc powód niesie nazwę usługi i operacji
        if step.kind != "service_call" and (problem := step_problem(spec, step)):
            world.forbid(f"step.{step.kind}", problem)
        async with self.sessionmaker() as s:
            steps = await s.scalar(
                select(func.count())
                .select_from(StepRun)
                .join(ProcessRun, ProcessRun.id == StepRun.run_id)
                .where(ProcessRun.world_id == here.id)
            )
        if (steps or 0) >= MAX_WORLD_STEPS:
            world.forbid("world.steps", f"Próba przekroczyła limit {MAX_WORLD_STEPS} kroków.")

    async def close_world(self, here: world.World) -> None:
        """Odmowa: świat zamknięty, a wszystkie jego trwające przebiegi kończą się tym samym powodem."""
        refusal = here.refused[0]
        if self.worlds is not None:
            await self.worlds.refuse(here.id, refusal)
        await self._end_world_runs(here.id, "failed", refusal["message"])

    async def _end_world_runs(
        self, world_id: str, status: str, message: str, actor_id: str | None = None
    ) -> None:
        async with self.sessionmaker() as s:
            for run in await s.scalars(
                select(ProcessRun).where(
                    ProcessRun.world_id == world_id, ProcessRun.status.in_(OPEN_STATUSES)
                )
            ):
                await self._finish(s, run, status, message, actor_id=actor_id)
            await s.commit()

    async def stop_world(self, here: world.World, actor_id: str) -> None:
        """Człowiek przerywa próbę. Świat musi być już zamknięty, żeby żaden przebieg do niego nie wrócił."""
        with world.entered(here):
            await self._end_world_runs(here.id, "cancelled", "Próba przerwana.", actor_id)

    @staticmethod
    async def delete_world(s: AsyncSession, world_id: str) -> None:
        """Usuwa przebiegi świata z krokami i zadaniami. Bez commitu, świat musi być już zamknięty."""
        runs = select(ProcessRun.id).where(ProcessRun.world_id == world_id)
        await s.execute(delete(human.HumanTask).where(human.HumanTask.world_id == world_id))
        await s.execute(delete(StepRun).where(StepRun.run_id.in_(runs)))
        await s.execute(delete(ProcessRun).where(ProcessRun.world_id == world_id))

    async def settle_world(self, world_id: str, *, force: bool = False) -> bool:
        """Gdy w świecie nikt nie pracuje: przesuwa zegar do najbliższego terminu i budzi czekających, a bez
        trwających przebiegów kończy próbę. Na odpowiedź człowieka zegar czeka, chyba że ``force``.
        ``True`` = zegar się przesunął."""
        if self.worlds is None or self._world_drives.get(world_id):
            return False
        async with self.sessionmaker() as s:
            rows: list[Any] = list(
                await s.execute(
                    select(ProcessRun.id, ProcessRun.status, ProcessRun.wake_at).where(
                        ProcessRun.world_id == world_id, ProcessRun.status.in_(OPEN_STATUSES)
                    )
                )
            )
        if not rows:
            await self.worlds.finish(world_id)
            return False
        held = {"running"} if force else {"running", "waiting_human", "paused"}
        times = [r.wake_at for r in rows if r.status == "waiting_time" and r.wake_at is not None]
        if any(r.status in held for r in rows) or not times:
            return False
        due = min(times)
        here = await self._enter_world(world_id)
        with world.entered(here):
            try:
                if not here.refused and due > here.now:
                    if not await self.worlds.advance(world_id, here.now, due):
                        return False
            except world.WorldClosed as exc:  # koniec horyzontu zegara
                here.refused.append({"code": exc.code, "door": "clock", "message": exc.message})
            if here.refused:
                await self.close_world(here)
                return False
        await self._wake_world(world_id, max(due, here.now))
        return True

    async def _wake_world(self, world_id: str, now: datetime) -> None:
        async with self.sessionmaker() as s:
            ids = list(
                await s.scalars(
                    select(ProcessRun.id).where(
                        ProcessRun.world_id == world_id,
                        ProcessRun.status == "waiting_time",
                        ProcessRun.wake_at <= now,
                    )
                )
            )
            woken = []
            for run_id in ids:
                done = await s.execute(
                    update(ProcessRun)
                    .where(ProcessRun.id == run_id, ProcessRun.status == "waiting_time")
                    .values(status="running")
                )
                if done.rowcount == 1:  # type: ignore[attr-defined]
                    woken.append(run_id)
            await s.commit()
        for run_id in woken:
            self.spawn(run_id)

    async def settle_worlds(self) -> None:
        """Cykl silnika: światy, których zegar stanął przez restart węzła."""
        if self.worlds is not None:
            for world_id in await self.worlds.unsettled():
                await self.settle_world(world_id)
