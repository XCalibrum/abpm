# SPDX-License-Identifier: LicenseRef-ABPM
"""Krok „Wywołaj usługę”, którego skutek czeka w poczekalni (port do modułu ``effects``).

Numer skutku trafia do ``state.pending`` przed odłożeniem, więc po restarcie krok wraca do tego samego skutku zamiast
odkładać drugi. Przebieg czeka bez terminu (``wake_at`` puste) i budzi go poczekalnia. Skutek niepewny zmienia stan
przebiegu na „czeka na człowieka”. Czekanie nie zależy od żadnego innego przebiegu, więc nie tworzy zakleszczenia.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.taint import OWN_DATA, Mark
from modules import services
from modules.engine.models import ProcessRun, StepRun
from modules.processes import ProcessSpec, Step

PHASE = "effect"
WAITING = ("waiting_time", "waiting_human")


@dataclass(frozen=True)
class EffectState:
    """Stan skutku, na który czeka krok."""

    number: str
    #: wynik znany: krok może iść dalej albo skończyć się błędem
    settled: bool
    #: wynik niepewny, rozstrzyga człowiek
    undecided: bool
    ok: bool
    message: str
    #: odpowiedź usługi jak z ``ServiceGateway.call``. Brak, gdy wynik potwierdził człowiek albo nic nie wyszło
    response: dict[str, Any] | None
    args: dict[str, Any]


class Holds(Protocol):
    async def look(self, s: AsyncSession, effect_id: str) -> EffectState | None: ...

    async def forget(self, effect_id: str) -> None: ...

    async def stop_runs(self, s: AsyncSession, run_ids: list[str]) -> None: ...


class Holding:
    """Część silnika (``Engine``) odpowiedzialna za czekanie na skutek."""

    #: wpinany w ``app/wiring.py``
    holds: Holds | None = None

    if TYPE_CHECKING:  # dostarcza ``Engine``
        sessionmaker: async_sessionmaker[AsyncSession]

        async def _load(
            self, s: AsyncSession, run_id: str
        ) -> tuple[ProcessRun, ProcessSpec, dict[str, Any]]: ...
        async def _fail_step(
            self, run_id: str, rec_id: str | None, step: Step, message: str
        ) -> bool: ...
        async def _service_done(
            self,
            run_id: str,
            rec_id: str,
            step: Step,
            args: dict[str, Any],
            result: dict[str, Any],
            origin: Mark,
        ) -> bool: ...
        def spawn(self, run_id: str) -> None: ...

    async def _at_effect(self, run_id: str, step: Step) -> bool:
        """Krok ze skutkiem w poczekalni: czekaj dalej albo przejmij wynik."""
        async with self.sessionmaker() as s:
            run, _spec, st = await self._load(s, run_id)
            pending = st["pending"]
            effect_id, rec_id = pending["effect"], pending["record"]
            if self.holds is None:
                return await self._fail_step(run_id, rec_id, step, "Poczekalnia nie działa.")
            state = await self.holds.look(s, effect_id)
            if state is None:
                # awaria przed odłożeniem: skutku nie ma i nic nie wyszło, krok zaczyna od początku
                st["pending"] = None
                run.state = st
                await s.commit()
                return True
            if not state.settled:
                rec = await s.get(StepRun, rec_id)
                if rec is not None:
                    rec.status, rec.finished_at, rec.note = "waiting", None, _note(state)
                # warunkowo, żeby nie cofnąć anulowania, które weszło w tej chwili
                waits = await s.execute(
                    update(ProcessRun)
                    .where(ProcessRun.id == run_id, ProcessRun.status == "running")
                    .values(
                        status="waiting_human" if state.undecided else "waiting_time", wake_at=None
                    )
                )
                if waits.rowcount != 1:  # type: ignore[attr-defined]
                    return False
                await s.commit()
            svc = await s.get(services.Service, step.service_id or "")
            origin = services.response_mark(svc) if svc is not None else OWN_DATA
        if not state.settled:
            # skutek mógł się rozstrzygnąć, zanim zapisaliśmy czekanie
            return await self._effect_free(run_id)
        if state.response is not None:
            going = await self._service_done(
                run_id, rec_id, step, state.args, state.response, origin
            )
        elif state.ok:
            answer = {"status": None, "ok": True, "body": state.message}
            going = await self._service_done(run_id, rec_id, step, state.args, answer, origin)
        else:
            going = await self._fail_step(run_id, rec_id, step, state.message)
        await self.holds.forget(effect_id)
        return going

    async def _effect_free(self, run_id: str) -> bool:
        """``True`` = skutek rozstrzygnięty i przebieg wrócił do pracy (tylko u jednego wołającego)."""
        async with self.sessionmaker() as s:
            run = await s.get(ProcessRun, run_id)
            pending = (run.state or {}).get("pending") or {} if run is not None else {}
            if run is None or run.status not in WAITING or pending.get("phase") != PHASE:
                return False
            state = await self.holds.look(s, pending["effect"]) if self.holds is not None else None
            if state is not None and not state.settled:
                if state.undecided and run.status == "waiting_time":
                    await s.execute(
                        update(ProcessRun)
                        .where(ProcessRun.id == run_id, ProcessRun.status == "waiting_time")
                        .values(status="waiting_human")
                    )
                    await s.execute(
                        update(StepRun)
                        .where(StepRun.id == pending["record"], StepRun.status == "waiting")
                        .values(note=_note(state))
                    )
                    await s.commit()
                return False
            result = await s.execute(
                update(ProcessRun)
                .where(ProcessRun.id == run_id, ProcessRun.status.in_(WAITING))
                .values(status="running")
            )
            await s.commit()
        return bool(result.rowcount == 1)  # type: ignore[attr-defined]

    async def wake_effect(self, run_id: str) -> None:
        """Poczekalnia rozstrzygnęła skutek przebiegu."""
        if await self._effect_free(run_id):
            self.spawn(run_id)


def _note(state: EffectState) -> str:
    if state.undecided:
        return f"Wynik niepewny. Sprawdź po drugiej stronie i rozstrzygnij skutek {state.number}."
    return f"Skutek {state.number} czeka w poczekalni."
