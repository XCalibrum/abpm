# SPDX-License-Identifier: LicenseRef-ABPM
"""Poczekalnia: wybrane skutki czekają ustalony czas i można je zatrzymać, zanim wyjdą.

Skutek wychodzi raz albo wcale. Pilnują tego przejścia stanu robione wyłącznie warunkowym UPDATE:

* ``waiting → sending`` tuż przed wysłaniem (``claim``), dokładnie raz na skutek i tylko w trwającym przebiegu,
* ``waiting → stopped`` z przycisku albo z końca przebiegu,
* ``waiting → unsent``, gdy ponowne sprawdzenie przed wysłaniem się nie powiodło,
* ``sending → done | uncertain | unsent`` po wysłaniu.

Nic nie wraca do ``waiting``. Po awarii w trakcie wysyłki dzierżawa (ADR-005) wygasa i skutek jest „niepewny”, a
rozstrzyga go człowiek. Bez zapisu ``claim`` nic nie wychodzi, więc tu, inaczej niż w dzienniku, błąd bazy zatrzymuje
wywołanie: bez niego nie ma gwarancji jednej wysyłki.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import timedelta
from functools import partial
from typing import Any, Protocol

from sqlalchemy import CursorResult, Update, exists, null, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import crypto, world
from app.core.db import utcnow
from app.core.errors import Conflict, DomainError
from app.core.nodes import NODE_ID, RENEW_SECONDS, lease_until
from app.core.redaction import redact_message
from modules import audit
from modules.effects.models import Effect
from modules.effects.service import MAX_ERROR, new_effect, origin, undecided
from modules.engine import EffectState, ProcessRun, StepRun
from modules.identity import Principal, new_id
from modules.processes import ProcessSpec
from modules.runtime import AgentRun
from modules.services import EffectCall, EffectResult, Held

log = logging.getLogger(__name__)

TICK_SECONDS = 5.0
#: ile wysyłek naraz prowadzi jeden węzeł (skutki jednego przebiegu idą po kolei)
MAX_SENDING = 20
#: ile sekund zamykany serwer czeka na trwające wysyłki, zanim je przerwie (przerwana jest „niepewna”)
SHUTDOWN_SECONDS = 10.0
PROCESS_ENDED = ("failed", "cancelled")
AGENT_ENDED = ("failed", "cancelled", "timeout")
RUN_ENDED = "Zatrzymane, bo przebieg został przerwany. Nic nie wyszło."
LOST = (
    "Serwer przestał działać w trakcie wysyłania. Sprawdź po drugiej stronie, czy skutek zaszedł."
)
ENDINGS = {
    "sending": "Za późno, ten skutek właśnie wychodzi.",
    "done": "Za późno, ten skutek już wyszedł.",
    "uncertain": "Za późno, ten skutek mógł już wyjść.",
    "stopped": "Ten skutek jest już zatrzymany.",
    "unsent": "Ten skutek nie wyszedł.",
}


@dataclass(frozen=True)
class Item:
    """Skutek, który odczekał swoje: komplet danych do wysłania."""

    id: str
    run_id: str
    step_run_id: str | None
    #: agent, który wywołał operację (brak = krok „Wywołaj usługę”)
    agent_id: str | None
    service_id: str
    operation: str
    scope: str
    args: dict[str, Any]
    environment: str = ""


@dataclass(frozen=True)
class Reply:
    """Odpowiedź po wysłaniu. ``response`` dostaje krok procesu, który na nią czeka."""

    ok: bool
    status: int | None = None
    response: dict[str, Any] | None = None


class Sender(Protocol):
    """Jak wysłać skutek danego rodzaju. ``send`` woła ``WaitingRoom.claim`` tuż przed wyjściem na zewnątrz."""

    async def check(self, s: AsyncSession, effect: Effect) -> None:
        """Czy skutek nadal wolno wysłać. ``DomainError`` = nie wychodzi."""
        ...

    async def send(self, item: Item) -> Reply: ...

    def maybe_sent(self, exc: BaseException) -> bool: ...


def sealed_args(effect_id: str) -> str:
    return f"effect:{effect_id}:args"


def sealed_result(effect_id: str) -> str:
    return f"effect:{effect_id}:result"


async def run_ended(s: AsyncSession, e: Effect) -> bool:
    """Czy przebieg skutku (albo dowolny nad nim) został przerwany lub jego krok unieważniony."""
    if e.step_run_id:
        step = await s.get(StepRun, e.step_run_id)
        if step is not None and step.voided:
            return True
    agent_id = e.agent_run_id
    while agent_id:
        agent = await s.get(AgentRun, agent_id)
        if agent is None:
            break
        if agent.status in AGENT_ENDED:
            return True
        agent_id = agent.parent_run_id
    run_id = e.process_run_id
    while run_id:
        run = await s.get(ProcessRun, run_id)
        if run is None:
            break
        state = run.state or {}
        if run.status in PROCESS_ENDED or state.get("voided"):
            return True
        run_id = run.parent_run_id or (state.get("parent") or {}).get("run")
    return False


def _ended_clause() -> Any:
    """To samo dla bezpośredniego przebiegu i kroku, w jednym zapytaniu z przejściem stanu."""
    return or_(
        exists().where(
            ProcessRun.id == Effect.process_run_id, ProcessRun.status.in_(PROCESS_ENDED)
        ),
        exists().where(AgentRun.id == Effect.agent_run_id, AgentRun.status.in_(AGENT_ENDED)),
        exists().where(StepRun.id == Effect.step_run_id, StepRun.voided.is_(True)),
    )


async def _changed(s: AsyncSession, statement: Update) -> bool:
    result = await s.execute(statement.execution_options(synchronize_session=False))
    assert isinstance(result, CursorResult)
    return result.rowcount > 0


class WaitingRoom:
    """Porty ``services.EffectHold`` (odłożenie i zajęcie) i ``engine.Holds`` (krok, który czeka na wynik)."""

    def __init__(
        self, sessionmaker: async_sessionmaker[AsyncSession], node_id: str = NODE_ID
    ) -> None:
        self.sessionmaker = sessionmaker
        self.node_id = node_id
        #: rodzaj skutku → jak go wysłać (usługi i poczta, wpinane w ``app/wiring.py``)
        self.senders: dict[str, Sender] = {}
        #: budzi krok procesu, który czeka na skutek (silnik)
        self.wake: Callable[[str], Awaitable[None]] | None = None
        self._claimed: set[str] = set()
        #: przebieg → zadanie, które wysyła jego skutki
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._sending: set[str] = set()

    # ---------------------------------------------------------------- odłożenie

    async def hold(
        self, call: EffectCall, *, minutes: int, scope: str = "", effect_id: str | None = None
    ) -> Held | None:
        """Odkłada skutek. ``None``: krok procesu ma wyjątek i skutek wychodzi od razu."""
        world.forbid("effects.hold", "W próbie nic nie trafia do poczekalni.")
        async with self.sessionmaker() as s:
            agent_run, process_run, step = await origin(s, call.run_id, call.step_run_id)
            if agent_run is None and process_run is None:
                raise DomainError(
                    "effects.no_run",
                    "Ta operacja czeka w poczekalni, więc działa tylko w przebiegu. Nic nie wyszło.",
                    status_code=409,
                )
            if step is not None and await _excepted(s, step):
                return None
            row = new_effect(call, agent_run, process_run, step, EffectResult(outcome="uncertain"))
            row.id = effect_id or new_id()
            row.outcome, row.held, row.scope = "waiting", True, scope
            row.send_at = call.started_at + timedelta(minutes=minutes)
            row.payload = crypto.seal(call.args, sealed_args(row.id))
            if await run_ended(s, row):
                raise DomainError(
                    "effects.run_ended",
                    "Przebieg już się zakończył, więc operacja nie trafiła do poczekalni.",
                    status_code=409,
                )
            s.add(row)
            audit.record(
                s,
                action="effect.hold",
                actor_type=audit.ActorType.SYSTEM,
                target_type="effect",
                target_id=row.id,
                run_id=call.run_id,
                data={
                    "service": call.service_name,
                    "operation": call.operation,
                    "send_at": row.send_at.isoformat(),
                },
            )
            await s.commit()
            return Held(id=row.id, number=row.id[:8], send_at=row.send_at)

    # ---------------------------------------------------------------- wysyłka

    async def claim(self, effect_id: str) -> None:
        """Ostatni zapis przed wyjściem na zewnątrz. Udaje się najwyżej raz, a bez niego nic nie wychodzi.
        Razem z nim znikają zaszyfrowane dane, bo drugiej wysyłki nie będzie."""
        world.forbid("effects.claim", "Bliźniak niczego nie wysyła z poczekalni.")
        now = utcnow()
        async with self.sessionmaker() as s:
            taken = await _changed(
                s,
                update(Effect)
                .where(
                    Effect.id == effect_id,
                    Effect.outcome == "waiting",
                    Effect.send_at <= now,
                    ~_ended_clause(),
                )
                .values(
                    outcome="sending",
                    owner_node=self.node_id,
                    lease_until=lease_until(now),
                    started_at=now,
                    payload=null(),
                ),
            )
            await s.commit()
        if not taken:
            raise Conflict("effects.gone", "Ten skutek nie czeka już na wysłanie.")
        self._claimed.add(effect_id)

    async def release_due(self) -> int:
        """Zaczyna wysyłkę skutków, którym minął czas. Zwraca liczbę przebiegów, które ruszyły."""
        async with self.sessionmaker() as s:
            rows = await s.execute(
                select(Effect.id, Effect.process_run_id, Effect.agent_run_id)
                .where(Effect.outcome == "waiting", Effect.send_at <= utcnow())
                .order_by(Effect.send_at, Effect.started_at, Effect.id)
                .limit(500)
            )
            due: dict[str, list[str]] = {}
            for effect_id, process_run, agent_run in rows:
                due.setdefault(process_run or agent_run or effect_id, []).append(effect_id)
        started = 0
        for run_id, ids in due.items():
            if run_id in self._tasks:
                continue
            if len(self._tasks) >= MAX_SENDING:
                break
            task = asyncio.create_task(self._send_all(ids))
            self._tasks[run_id] = task
            task.add_done_callback(partial(self._done, run_id))
            started += 1
        return started

    def _done(self, run_id: str, _task: asyncio.Task[None]) -> None:
        self._tasks.pop(run_id, None)

    async def drain(self) -> None:
        """Czeka na trwające wysyłki (zamykanie serwera i testy)."""
        while self._tasks:
            await asyncio.gather(*self._tasks.values(), return_exceptions=True)
            await asyncio.sleep(0)

    async def shutdown(self) -> None:
        tasks = list(self._tasks.values())
        if not tasks:
            return
        _done, late = await asyncio.wait(tasks, timeout=SHUTDOWN_SECONDS)
        for task in late:
            task.cancel()
        await asyncio.gather(*late, return_exceptions=True)

    async def _send_all(self, ids: list[str]) -> None:
        for effect_id in ids:
            try:
                await self._send(effect_id)
            except Exception:
                # przed zajęciem skutek dalej czeka i wróci w następnym obiegu, po zajęciu rozstrzygnie go dzierżawa
                log.exception("Wysyłka skutku %s z poczekalni zawiodła", effect_id)

    async def _send(self, effect_id: str) -> None:
        async with self.sessionmaker() as s:
            e = await s.get(Effect, effect_id)
            if e is None or e.outcome != "waiting":
                return
            if await run_ended(s, e):
                await self._leave(effect_id, "stopped", RUN_ENDED)
                return
            sender = self.senders.get(e.kind)
            try:
                if sender is None:
                    raise DomainError("effects.kind", "Tego rodzaju skutku nie da się już wysłać.")
                await sender.check(s, e)
                item = await self._item(s, e)
            except DomainError as exc:
                await self._leave(effect_id, "unsent", _not_sent(exc.message))
                return
        started = utcnow()
        self._sending.add(effect_id)
        renew = asyncio.create_task(self._renew(effect_id))
        reply: Reply | None = None
        try:
            reply = await sender.send(item)
        except DomainError as exc:
            if exc.code == "effects.gone":
                return  # zatrzymany w ostatniej chwili albo wysyła go inny węzeł
            if effect_id not in self._claimed:
                await self._leave(effect_id, "unsent", _not_sent(exc.message))
            elif sender.maybe_sent(exc):
                await self._settle(effect_id, started, "uncertain", error=exc.message)
            else:
                await self._settle(effect_id, started, "unsent", error=_not_sent(exc.message))
        except BaseException:
            if effect_id in self._claimed:
                await self._settle(effect_id, started, "uncertain", error=LOST)
            raise
        else:
            await self._settle(
                effect_id,
                started,
                "done" if reply.ok else "uncertain",
                status=reply.status,
                # odpowiedź jest potrzebna tylko krokowi, który na nią czeka
                result=None
                if item.agent_id or reply.response is None
                else {"out": reply.response, "args": item.args},
            )
        finally:
            renew.cancel()
            self._sending.discard(effect_id)
            self._claimed.discard(effect_id)

    async def _item(self, s: AsyncSession, e: Effect) -> Item:
        agent = await s.get(AgentRun, e.agent_run_id) if e.agent_run_id else None
        try:
            args = crypto.unseal(e.payload, sealed_args(e.id))
        except ValueError as exc:
            raise DomainError(
                "effects.unreadable", "Nie da się odczytać zaszyfrowanych danych wywołania."
            ) from exc
        return Item(
            id=e.id,
            run_id=e.agent_run_id or e.process_run_id or "",
            step_run_id=e.step_run_id,
            agent_id=agent.agent_id if agent else None,
            service_id=e.service_id,
            operation=e.operation,
            scope=e.scope,
            environment=e.environment,
            args=args if isinstance(args, dict) else {},
        )

    async def _renew(self, effect_id: str) -> None:
        while True:
            await asyncio.sleep(RENEW_SECONDS)
            try:
                async with self.sessionmaker() as s:
                    await _changed(
                        s,
                        update(Effect)
                        .where(
                            Effect.id == effect_id,
                            Effect.outcome == "sending",
                            Effect.owner_node == self.node_id,
                        )
                        .values(lease_until=lease_until()),
                    )
                    await s.commit()
            except Exception:
                log.warning("Nie odnowiono dzierżawy skutku %s", effect_id, exc_info=True)

    async def _leave(self, effect_id: str, outcome: str, error: str) -> bool:
        """Skutek opuszcza poczekalnię bez wysłania."""
        async with self.sessionmaker() as s:
            left = await _changed(
                s,
                update(Effect)
                .where(Effect.id == effect_id, Effect.outcome == "waiting")
                .values(outcome=outcome, error=error[:MAX_ERROR], payload=null()),
            )
            await s.commit()
        if left:
            await self._wake_step(effect_id)
        return left

    async def _settle(
        self,
        effect_id: str,
        started: Any,
        outcome: str,
        *,
        status: int | None = None,
        error: str | None = None,
        result: dict[str, Any] | None = None,
    ) -> None:
        """Wynik wysyłki. Poprawia też skutek uznany za „niepewny” po wygaśnięciu dzierżawy, dopóki nie rozstrzygnął
        go człowiek."""
        sealed = crypto.seal(json.loads(json.dumps(result, default=str)), sealed_result(effect_id))
        async with self.sessionmaker() as s:
            await _changed(
                s,
                update(Effect)
                .where(
                    Effect.id == effect_id,
                    Effect.outcome.in_(("sending", "uncertain")),
                    Effect.owner_node == self.node_id,
                    Effect.decided_at.is_(None),
                )
                .values(
                    outcome=outcome,
                    status=status,
                    error=redact_message(error, MAX_ERROR) if error else None,
                    duration_ms=int((utcnow() - started).total_seconds() * 1000),
                    lease_until=None,
                    result=null() if result is None else sealed,
                ),
            )
            await s.commit()
        await self._wake_step(effect_id)

    async def _wake_step(self, effect_id: str) -> None:
        async with self.sessionmaker() as s:
            e = await s.get(Effect, effect_id)
        if e is None or e.agent_run_id or e.process_run_id is None or self.wake is None:
            return
        try:
            await self.wake(e.process_run_id)
        except Exception:
            log.exception("Nie obudzono przebiegu %s, zrobi to następny obieg", e.process_run_id)

    # ---------------------------------------------------------------- decyzje człowieka

    async def stop(self, s: AsyncSession, effect: Effect, actor: Principal) -> None:
        who = actor.display_name or actor.username or "użytkownik"
        message = f"Zatrzymano w poczekalni ({who}). Nic nie wyszło."
        await self._decide(s, effect, actor, "waiting", "stopped", message, "effect.stop")

    async def resolve(
        self, s: AsyncSession, effect: Effect, actor: Principal, happened: bool
    ) -> None:
        """Człowiek sprawdził po drugiej stronie, czy niepewny skutek zaszedł. Nic nie jest wysyłane ponownie."""
        if not undecided(effect):
            raise Conflict("effects.settled", "Wynik tego skutku jest już znany.")
        who = actor.display_name or actor.username or "użytkownik"
        message = f"{'Potwierdzone' if happened else 'Nie zaszło'} według sprawdzenia ({who})."
        await self._decide(
            s,
            effect,
            actor,
            "uncertain",
            "done" if happened else "unsent",
            message,
            "effect.resolve",
        )

    async def _decide(
        self,
        s: AsyncSession,
        effect: Effect,
        actor: Principal,
        before: str,
        after: str,
        message: str,
        action: str,
    ) -> None:
        won = await _changed(
            s,
            update(Effect)
            .where(Effect.id == effect.id, Effect.outcome == before, Effect.decided_at.is_(None))
            .values(
                outcome=after,
                error=message[:MAX_ERROR],
                decided_by=actor.user_id,
                decided_at=utcnow(),
                payload=null(),
            ),
        )
        if not won:
            await s.rollback()
            await s.refresh(effect)
            raise Conflict(
                "effects.too_late", ENDINGS.get(effect.outcome, "Stan skutku się zmienił.")
            )
        audit.record(
            s,
            action=action,
            actor_type=audit.ActorType.USER,
            actor_id=actor.user_id,
            target_type="effect",
            target_id=effect.id,
            run_id=effect.agent_run_id or effect.process_run_id,
            data={
                "service": effect.service_name,
                "operation": effect.operation,
                "outcome": after,
            },
        )
        await s.commit()
        await s.refresh(effect)
        await self._wake_step(effect.id)

    # ---------------------------------------------------------------- port silnika

    async def look(self, s: AsyncSession, effect_id: str) -> EffectState | None:
        e = await s.get(Effect, effect_id, populate_existing=True)
        if e is None:
            return None
        waits = e.outcome in ("waiting", "sending") or undecided(e)
        result: dict[str, Any] = {}
        if not waits and e.result is not None:
            try:
                result = crypto.unseal(e.result, sealed_result(e.id)) or {}
            except ValueError:
                log.warning("Nie da się odczytać odpowiedzi skutku %s", e.id)
        return EffectState(
            number=e.id[:8],
            settled=not waits,
            undecided=undecided(e),
            ok=e.outcome == "done",
            message=e.error or f"Usługa odpowiedziała statusem {e.status}.",
            # odpowiedź 5xx nie liczy się, gdy człowiek sprawdził, co naprawdę zaszło
            response=None if e.decided_at else result.get("out"),
            args=result.get("args") or {},
        )

    async def forget(self, effect_id: str) -> None:
        """Krok przejął odpowiedź, więc zaszyfrowana kopia znika."""
        async with self.sessionmaker() as s:
            await _changed(
                s,
                update(Effect).where(Effect.id == effect_id).values(result=null(), payload=null()),
            )
            await s.commit()

    async def stop_runs(self, s: AsyncSession, run_ids: list[str]) -> None:
        """Przerwany przebieg zabiera swoje czekające skutki, w tej samej transakcji (bez commitu)."""
        await _changed(
            s,
            update(Effect)
            .where(Effect.process_run_id.in_(run_ids), Effect.outcome == "waiting")
            .values(outcome="stopped", error=RUN_ENDED, payload=null()),
        )
        await _changed(
            s, update(Effect).where(Effect.process_run_id.in_(run_ids)).values(result=null())
        )

    # ---------------------------------------------------------------- praca w tle

    async def sweep(self) -> None:
        """Porządki po awariach: porzucone wysyłki, skutki przerwanych przebiegów, niedostarczone obudzenia."""
        now = utcnow()
        async with self.sessionmaker() as s:
            lost = list(
                await s.scalars(
                    select(Effect.id).where(
                        Effect.outcome == "sending",
                        Effect.lease_until < now,
                        Effect.id.not_in(self._sending),
                    )
                )
            )
            for effect_id in lost:
                await _changed(
                    s,
                    update(Effect)
                    .where(
                        Effect.id == effect_id,
                        Effect.outcome == "sending",
                        Effect.lease_until < now,
                    )
                    .values(outcome="uncertain", error=LOST, lease_until=None),
                )
            await _changed(
                s,
                update(Effect)
                .where(Effect.outcome == "waiting", _ended_clause())
                .values(outcome="stopped", error=RUN_ENDED, payload=null()),
            )
            await s.commit()
            # krok czeka, a jego skutek jest już rozstrzygnięty (albo czeka na człowieka)
            stuck = list(
                await s.scalars(
                    select(ProcessRun.id)
                    .join(Effect, Effect.process_run_id == ProcessRun.id)
                    .where(
                        Effect.held.is_(True),
                        Effect.agent_run_id.is_(None),
                        Effect.outcome.not_in(("waiting", "sending")),
                        ProcessRun.status.in_(("waiting_time", "waiting_human")),
                    )
                    .distinct()
                )
            )
        if self.wake is not None:
            for run_id in stuck:
                await self.wake(run_id)

    async def loop(self) -> None:
        """Tylko węzeł prowadzący pracę w tle. Drugi węzeł w tym samym czasie niczego nie wyśle podwójnie."""
        while True:
            for work in (self.sweep, self.release_due):
                try:
                    await work()
                except Exception:
                    log.exception("Obieg poczekalni zawiódł")
            await asyncio.sleep(TICK_SECONDS)


def _not_sent(message: str) -> str:
    return f"Nie wysłano: {message}"


async def _excepted(s: AsyncSession, step: StepRun) -> bool:
    """Czy krok procesu ma wyjątek „bez poczekalni”. Dotyczy też agenta pracującego w tym kroku."""
    run = await s.get(ProcessRun, step.run_id)
    found = ProcessSpec.model_validate(run.spec).step(step.step_id) if run is not None else None
    return found is not None and found.skip_hold


async def reseal(s: AsyncSession) -> int:
    """Rotacja klucza: przeszyfrowuje dane czekających skutków. Zwraca liczbę zmienionych wierszy."""
    changed = 0
    for e in await s.scalars(
        select(Effect).where(or_(Effect.payload.is_not(None), Effect.result.is_not(None)))
    ):
        payload = crypto.rotate(e.payload, sealed_args(e.id))
        result = crypto.rotate(e.result, sealed_result(e.id))
        if payload != e.payload or result != e.result:
            e.payload, e.result = payload, result
            changed += 1
    await s.commit()
    return changed
