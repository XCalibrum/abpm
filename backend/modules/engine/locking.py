# SPDX-License-Identifier: LicenseRef-ABPM
"""Transakcja na rozgałęzieniu: czekanie na zablokowany rekord, limit czasu, zakleszczenia i zakończenie transakcji.

Blokady i dziennik cofania prowadzi ``modules.objects.locks``. Krok, który trafił na cudzą blokadę, nie zajmuje
wątku: przebieg czeka (``state.lock_wait``, status ``waiting_time``) i wraca po zwolnieniu blokady albo z ``tick``.
"""

from __future__ import annotations

import copy
import logging
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import world
from app.core.db import utcnow
from modules import objects
from modules.engine.models import OPEN_STATUSES, ProcessRun, StepRun
from modules.processes import ProcessSpec, Step

log = logging.getLogger("abpm.engine")

#: limit czekania na blokadę dla zapisów spoza transakcji
DEFAULT_TIMEOUT = 300
#: co ile sekund czekający przebieg sprawdza blokadę, gdy nikt go nie obudził
RETRY_SECONDS = 5


class Locking:
    """Część silnika (``Engine``) odpowiedzialna za blokady rekordów."""

    if TYPE_CHECKING:  # dostarcza ``Engine``
        sessionmaker: async_sessionmaker[AsyncSession]

        async def _load(
            self, s: AsyncSession, run_id: str
        ) -> tuple[ProcessRun, ProcessSpec, dict[str, Any]]: ...
        async def _record(self, s: AsyncSession, run: ProcessRun, step: Step) -> StepRun: ...
        async def _fail_step(
            self, run_id: str, rec_id: str | None, step: Step, message: str
        ) -> bool: ...
        async def _descendants(self, s: AsyncSession, ids: list[str]) -> list[ProcessRun]: ...
        def spawn(self, run_id: str, *, woken: bool = False) -> None: ...

    # ---------------------------------------------------------------- kto zapisuje

    def _writer(self, run: ProcessRun, st: dict[str, Any]) -> objects.locks.Writer:
        tx = st.get("tx") or {}
        run_id = run.id

        async def may_take(s: AsyncSession, lock: objects.locks.RecordLock) -> bool:
            return await self._may_take(s, lock.owner_run_id, run_id)

        return objects.locks.Writer(
            run_id=run.id,
            label=f"„{run.name}” ({str(st.get('root') or run.id)[:8]})",
            scope=tx.get("scope"),
            fork_id=str(tx.get("fork") or ""),
            may_take=may_take,
        )

    @staticmethod
    async def _may_take(s: AsyncSession, owner_id: str, run_id: str) -> bool:
        """W jednej transakcji: po gałęzi zakończonej sukcesem i po przebiegu nadrzędnym wolno pisać dalej."""
        owner = await s.get(ProcessRun, owner_id)
        if owner is None or owner.status == "succeeded":
            return True
        current = await s.get(ProcessRun, run_id)
        while current is not None:
            parent = current.parent_run_id or ((current.state or {}).get("parent") or {}).get("run")
            if parent == owner_id:
                return True
            current = await s.get(ProcessRun, parent) if parent else None
        return False

    @staticmethod
    async def _hold_turn(s: AsyncSession, run_id: str) -> bool:
        """Przed zapisem rekordów: czy przebieg nadal pracuje. Zapis warunkowy zajmuje bazę, więc anulowanie i cofanie
        transakcji nie wejdą między to sprawdzenie a zatwierdzenie zapisu."""
        result = await s.execute(
            update(ProcessRun)
            .where(ProcessRun.id == run_id, ProcessRun.status == "running")
            .values(status="running")
        )
        return bool(result.rowcount == 1)  # type: ignore[attr-defined]

    # ---------------------------------------------------------------- czekanie

    async def _blockers(self, s: AsyncSession, run_id: str) -> list[str]:
        """Na kogo czeka przebieg: posiadacz blokady, gałęzie albo podproces."""
        run = await s.get(ProcessRun, run_id)
        if run is None or run.status not in OPEN_STATUSES:
            return []
        st = run.state or {}
        if wait := st.get("lock_wait"):
            lock = await objects.locks.lock_of(s, wait["record"])
            tx = (st.get("tx") or {}).get("scope")
            if lock is None or (
                lock.scope_run_id == tx and await self._may_take(s, lock.owner_run_id, run_id)
            ):
                return []
            owner = await s.get(ProcessRun, lock.owner_run_id)
            # zakończona gałąź trzyma rekord do „Połącz” swojej transakcji
            open_owner = owner is not None and owner.status in OPEN_STATUSES
            return [lock.owner_run_id if open_owner else lock.scope_run_id]
        pending = st.get("pending") or {}
        if pending.get("phase") == "fork":
            return list(pending.get("children") or [])
        if pending.get("phase") == "sub":
            return [pending["child"]]
        return []

    async def _deadlocked(self, s: AsyncSession, run_id: str) -> bool:
        seen: set[str] = set()
        stack = await self._blockers(s, run_id)
        while stack:
            current = stack.pop()
            if current == run_id:
                return True
            if current in seen:
                continue
            seen.add(current)
            stack.extend(await self._blockers(s, current))
        return False

    async def _lock_wait(self, run_id: str, step: Step, locked: objects.locks.RecordLocked) -> bool:
        """Krok trafił na cudzą blokadę: czekaj, a po limicie czasu albo przy zakleszczeniu zakończ błędem."""
        now = utcnow()
        async with self.sessionmaker() as s:
            run, _spec, st = await self._load(s, run_id)
            if run.status != "running":
                return False
            wait = st.get("lock_wait") or {}
            if wait.get("record") != locked.record_id or wait.get("step") != step.id:
                wait = {"record": locked.record_id, "step": step.id, "since": now.isoformat()}
            if rec_id := wait.get("rec"):
                rec = await s.get(StepRun, rec_id)
            else:
                rec = await self._record(s, run, step)
                wait["rec"] = rec.id
            timeout = int((st.get("tx") or {}).get("timeout") or DEFAULT_TIMEOUT)
            deadline = datetime.fromisoformat(wait["since"]) + timedelta(seconds=timeout)
            wait["holder"] = locked.holder
            note = f"Czeka na blokadę rekordu trzymaną przez przebieg {locked.holder}."
            if rec is not None:
                rec.status, rec.note = "waiting", note
            st["lock_wait"] = wait
            run.state, run.status = st, "waiting_time"
            run.wake_at = min(deadline, now + timedelta(seconds=RETRY_SECONDS))
            await s.flush()
            failure = ""
            if now >= deadline:
                failure = (
                    f"Lock timeout: rekord {locked.record_id} jest zablokowany przez przebieg "
                    f"{locked.holder} dłużej niż {timeout} s."
                )
            elif await self._deadlocked(s, run_id):
                failure = (
                    f"Zakleszczenie: ten przebieg i przebieg {locked.holder} czekają na siebie "
                    f"(rekord {locked.record_id})."
                )
            if failure:
                st = copy.deepcopy(st)
                st.pop("lock_wait", None)
                run.state, run.status, run.wake_at = st, "running", None
            await s.commit()
            rec_id = wait["rec"]
        if failure:
            return await self._fail_step(run_id, rec_id, step, failure)
        # blokada mogła zniknąć, zanim zapisaliśmy czekanie
        return await self._lock_free(run_id)

    async def _lock_free(self, run_id: str) -> bool:
        """Budzi czekający przebieg, jeśli może już pisać. ``True`` = wrócił do pracy."""
        async with self.sessionmaker() as s:
            run = await s.get(ProcessRun, run_id)
            if (
                run is None
                or run.status != "waiting_time"
                or not (run.state or {}).get("lock_wait")
            ):
                return False
            if await self._blockers(s, run_id):
                return False
            result = await s.execute(
                update(ProcessRun)
                .where(ProcessRun.id == run_id, ProcessRun.status == "waiting_time")
                .values(status="running")
            )
            await s.commit()
        return bool(result.rowcount == 1)  # type: ignore[attr-defined]

    async def _wake_lock_waiters(self) -> None:
        if world.current() is not None:
            return  # przebieg próbny nie zakłada blokad i nie budzi prawdziwych przebiegów
        async with self.sessionmaker() as s:
            waiting = list(
                await s.scalars(
                    select(ProcessRun).where(
                        ProcessRun.status == "waiting_time",
                        ProcessRun.wake_at.is_not(None),
                        # w SQL: czekających na zegar mogą być tysiące, a ta lista idzie po każdym przebiegu
                        ProcessRun.state["lock_wait"].as_string().is_not(None),
                    )
                )
            )
            ids = [r.id for r in waiting]
        for run_id in ids:
            if await self._lock_free(run_id):
                self.spawn(run_id, woken=True)

    # ---------------------------------------------------------------- koniec transakcji

    async def _undo_run(self, s: AsyncSession, run: ProcessRun) -> None:
        """Przebieg zakończony błędem albo anulowany cofa swoje zapisy w transakcji (bez commitu)."""
        tx = (run.state or {}).get("tx")
        if tx:
            owners = {run.id, *(r.id for r in await self._descendants(s, [run.id]))}
            await objects.locks.rollback(s, tx["scope"], tx["fork"], owners=owners)
        else:
            await objects.locks.rollback(s, run.id)

    async def _sweep_locks(self) -> None:
        """Sprzątanie po restarcie: transakcje, których przebieg już się nie toczy."""
        async with self.sessionmaker() as s:
            for scope in await objects.locks.scopes(s):
                run = await s.get(ProcessRun, scope)
                if run is not None and run.status in OPEN_STATUSES:
                    continue
                if run is not None and run.status == "succeeded":
                    await objects.locks.release(s, scope)
                else:
                    await objects.locks.rollback(s, scope)
            await s.commit()

    @staticmethod
    async def _external_effects(s: AsyncSession, run_ids: list[str]) -> list[str]:
        """Kroki z efektem, którego nie da się cofnąć (usługa zewnętrzna, publikacja)."""
        rows = await s.scalars(
            select(StepRun)
            .where(
                StepRun.run_id.in_(run_ids),
                StepRun.kind.in_(("service_call", "publish")),
                StepRun.status == "done",
            )
            .order_by(StepRun.seq)
        )
        return [
            f"{'wywołanie usługi' if r.kind == 'service_call' else 'publikacja'} „{r.title}”"
            for r in rows
        ]
