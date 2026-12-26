# SPDX-License-Identifier: LicenseRef-ABPM
"""Światy próbne: start, wirtualny zegar, odpowiedzi człowieka, przerwanie i sprzątanie (port ``engine.worlds.Worlds``).

Zapis stanu świata odbywa się poza jego kontekstem: tabela ``twin_worlds`` nie jest na liście tabel, do których wolno
pisać w próbie, więc żaden krok nie otworzy świata ponownie ani nie przesunie sobie zegara.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import world
from app.core.db import utcnow
from app.core.errors import Conflict, DomainError, Issue, NotFound
from modules import audit, engine, human, objects, processes, settings
from modules.identity import Principal, access
from modules.twin.layer import shadow
from modules.twin.models import TwinRecord, TwinWorld

#: jak daleko od początku próby może dojść zegar
HORIZON = timedelta(days=366)
#: jak daleko od dziś wolno ustawić początek próby
MAX_SHIFT = timedelta(days=3660)
#: najwięcej otwartych prób jednej osoby
MAX_OPEN = 20
#: zamknięte próby starsze niż tyle dni znikają przy następnym starcie
KEEP_DAYS = 30
MAX_SHOWN_RUNS = 50
MAX_SHOWN_RECORDS = 200


def _off() -> DomainError:
    return Conflict("twin.disabled", "Bliźniak jest wyłączony w Ustawieniach.")


class Twins:
    def __init__(
        self, sessionmaker: async_sessionmaker[AsyncSession], process_engine: engine.Engine
    ) -> None:
        self.sessionmaker = sessionmaker
        self.engine = process_engine
        # jedyne miejsce, które otwiera tabele do zapisu w próbie
        world.allow_tables(
            engine.ProcessRun.__tablename__,
            engine.StepRun.__tablename__,
            human.HumanTask.__tablename__,
            audit.AuditLog.__tablename__,
            TwinRecord.__tablename__,
        )

    # ---------------------------------------------------------------- port silnika

    async def enter(self, world_id: str) -> world.World:
        if problem := world.unsupported():
            raise world.WorldClosed(world.CLOSED, problem)
        with world.entered(None):
            async with self.sessionmaker() as s:
                enabled = await settings.get_value(s, settings.TWIN_ENABLED)
                row = await s.get(TwinWorld, world_id)
        if not enabled:
            raise world.WorldClosed(world.CLOSED, _off().message)
        if row is None or row.status != "open":
            raise world.WorldClosed(world.CLOSED, "Ta próba jest już zakończona.")
        return world.World(row.id, row.clock)

    async def refuse(self, world_id: str, refusal: dict[str, str]) -> None:
        await self._close(world_id, "refused", refusal)

    async def finish(self, world_id: str) -> None:
        await self._close(world_id, "finished")

    async def _close(
        self, world_id: str, status: str, refusal: dict[str, str] | None = None
    ) -> bool:
        with world.entered(None):
            async with self.sessionmaker() as s:
                done = await s.execute(
                    update(TwinWorld)
                    .where(TwinWorld.id == world_id, TwinWorld.status == "open")
                    .values(status=status, refusal=refusal or {}, finished_at=utcnow())
                )
                await s.commit()
        return bool(done.rowcount == 1)  # type: ignore[attr-defined]

    async def advance(self, world_id: str, since: datetime, to: datetime) -> bool:
        with world.entered(None):
            async with self.sessionmaker() as s:
                start = await s.scalar(
                    select(TwinWorld.clock_start).where(TwinWorld.id == world_id)
                )
                if start is None or to > start + HORIZON:
                    raise world.WorldClosed(
                        world.CLOSED, f"Zegar próby dochodzi najdalej do {HORIZON.days} dni."
                    )
                done = await s.execute(
                    update(TwinWorld)
                    .where(
                        TwinWorld.id == world_id,
                        TwinWorld.status == "open",
                        TwinWorld.clock == since,
                    )
                    .values(clock=to)
                )
                await s.commit()
        return bool(done.rowcount == 1)  # type: ignore[attr-defined]

    async def unsettled(self) -> list[str]:
        async with self.sessionmaker() as s:
            return list(await s.scalars(select(TwinWorld.id).where(TwinWorld.status == "open")))

    # ---------------------------------------------------------------- API

    async def ensure_enabled(self, s: AsyncSession) -> None:
        if not await settings.get_value(s, settings.TWIN_ENABLED):
            raise _off()
        if problem := world.unsupported():
            raise Conflict("twin.unsupported", problem)

    async def get(self, s: AsyncSession, p: Principal, world_id: str) -> TwinWorld:
        """Próbę widzi osoba, która ją uruchomiła, i administrator."""
        row = await s.get(TwinWorld, world_id, populate_existing=True)
        if row is None or (row.owner_id != p.user_id and not access.is_admin(p)):
            raise NotFound("próba", world_id)
        return row

    async def start(
        self,
        s: AsyncSession,
        p: Principal,
        process_id: str,
        *,
        name: str = "",
        input_text: str = "",
        values: dict[str, Any] | None = None,
        records: list[tuple[str, str]] | None = None,
        at: datetime | None = None,
        partial: bool = False,
    ) -> TwinWorld:
        """Nowy świat z jednym przebiegiem. ``partial``: zacznij mimo kroków, których bliźniak nie wykona (próba
        zakończy się odmową, gdy do nich dojdzie)."""
        await self.ensure_enabled(s)
        process = await processes.get_for(s, p, process_id)
        spec = await processes.published_spec(s, process)
        found = [
            Issue("twin.step", text, f"steps.{step.id}")
            for step in spec.steps
            if (text := engine.step_problem(spec, step))
        ]
        if found and not partial:
            raise Conflict(
                "twin.not_ready", "Bliźniak nie wykona wszystkich kroków procesu.", issues=found
            )
        now = utcnow()
        clock = at or now
        if clock.tzinfo is None or abs(clock - now) > MAX_SHIFT:
            raise DomainError(
                "twin.bad_clock",
                "Podaj początek próby ze strefą czasową, najdalej 10 lat od dziś.",
                status_code=422,
            )
        opened = await s.scalar(
            select(func.count())
            .select_from(TwinWorld)
            .where(TwinWorld.owner_id == p.user_id, TwinWorld.status == "open")
        )
        if (opened or 0) >= MAX_OPEN:
            raise Conflict(
                "twin.too_many", f"Masz już {MAX_OPEN} otwartych prób. Zakończ którąś z nich."
            )
        await self.prune(s)
        row = TwinWorld(
            owner_id=p.user_id,
            process_id=process.id,
            name=(name.strip() or process.name)[:160],
            clock_start=clock,
            clock=clock,
        )
        s.add(row)
        await s.flush()
        audit.record(
            s,
            action="twin.start",
            actor_type=audit.ActorType.USER,
            actor_id=p.user_id,
            target_type="process",
            target_id=process.id,
            data={"world": row.id, "partial": partial},
        )
        await s.flush()
        with world.entered(world.World(row.id, clock)) as here:
            assert here is not None
            # przebieg i świat trafiają do bazy w jednym commicie
            await self.engine.start(
                s,
                p,
                process_id,
                input_text,
                values=values,
                source={"kind": "manual", "label": "Bliźniak"},
                records=records,
            )
            if here.refused:  # odmowa połknięta przez kod startu
                await self.engine.close_world(here)
        return row

    async def answer(
        self,
        s: AsyncSession,
        p: Principal,
        world_id: str,
        task_id: str,
        *,
        decision: human.Decision,
        text: str = "",
        values: dict[str, Any] | None = None,
    ) -> None:
        """Odpowiedź na zadanie próby. Budzi tylko silnik, bez pozostałych nasłuchiwaczy zadań."""
        row = await self._open(s, p, world_id)
        with world.entered(world.World(row.id, row.clock)):
            task = await human.complete(s, p, task_id, decision=decision, text=text, values=values)
            await s.commit()
            await self.engine.on_task_done(task)

    async def advance_clock(self, s: AsyncSession, p: Principal, world_id: str) -> bool:
        """Przesuwa zegar do najbliższego terminu, nawet gdy ktoś ma jeszcze zadanie do wykonania."""
        row = await self._open(s, p, world_id)
        return await self.engine.settle_world(row.id, force=True)

    async def cancel(self, s: AsyncSession, p: Principal, world_id: str) -> None:
        row = await self.get(s, p, world_id)  # wyłączenie funkcji nie blokuje przerwania
        if not await self._close(row.id, "cancelled"):
            raise Conflict("twin.not_open", "Ta próba jest już zakończona.")
        await self.engine.stop_world(world.World(row.id, row.clock), p.user_id)

    async def delete(self, s: AsyncSession, p: Principal, world_id: str) -> None:
        row = await self.get(s, p, world_id)
        if row.status == "open":
            raise Conflict("twin.open", "Próba jeszcze trwa. Przerwij ją, zanim ją usuniesz.")
        await self._remove(s, row.id)
        audit.record(
            s,
            action="twin.delete",
            actor_type=audit.ActorType.USER,
            actor_id=p.user_id,
            target_type="process",
            target_id=row.process_id,
            data={"world": row.id},
        )
        await s.commit()

    async def _open(self, s: AsyncSession, p: Principal, world_id: str) -> TwinWorld:
        row = await self.get(s, p, world_id)
        await self.ensure_enabled(s)
        if row.status != "open":
            raise Conflict("twin.not_open", "Ta próba jest już zakończona.")
        return row

    async def _remove(self, s: AsyncSession, world_id: str) -> None:
        await self.engine.delete_world(s, world_id)
        await s.execute(delete(TwinRecord).where(TwinRecord.world_id == world_id))
        await s.execute(delete(TwinWorld).where(TwinWorld.id == world_id))

    async def prune(self, s: AsyncSession) -> int:
        """Usuwa stare zamknięte próby, najwyżej 20 naraz. Bez commitu."""
        old = list(
            await s.scalars(
                select(TwinWorld.id)
                .where(
                    TwinWorld.status != "open",
                    TwinWorld.finished_at < utcnow() - timedelta(days=KEEP_DAYS),
                )
                .limit(20)
            )
        )
        for world_id in old:
            await self._remove(s, world_id)
        return len(old)

    async def listing(
        self, s: AsyncSession, p: Principal, *, limit: int, offset: int
    ) -> dict[str, Any]:
        where = [] if access.is_admin(p) else [TwinWorld.owner_id == p.user_id]
        rows = await s.scalars(
            select(TwinWorld)
            .where(*where)
            .order_by(TwinWorld.created_at.desc(), TwinWorld.id)
            .limit(max(1, min(limit, 100)))
            .offset(max(0, offset))
        )
        total = await s.scalar(select(func.count()).select_from(TwinWorld).where(*where))
        return {"items": [to_dict(r) for r in rows], "total": total or 0}

    async def view(self, s: AsyncSession, row: TwinWorld, *, records: bool) -> dict[str, Any]:
        """Próba z przebiegami, zadaniami i zmianami w danych. ``records``: czy pokazać treść rekordów."""
        runs = await s.scalars(
            select(engine.ProcessRun)
            .where(engine.ProcessRun.world_id == row.id)
            .order_by(engine.ProcessRun.created_at, engine.ProcessRun.id)
            .limit(MAX_SHOWN_RUNS)
        )
        tasks = await s.scalars(
            select(human.HumanTask)
            .where(human.HumanTask.world_id == row.id)
            .order_by(human.HumanTask.created_at, human.HumanTask.id)
        )
        changed = select(TwinRecord).where(TwinRecord.world_id == row.id)
        out = to_dict(row)
        out["runs"] = [await engine.detail(s, r) for r in runs]
        out["tasks"] = [human.to_dict(t) for t in tasks]
        out["records_total"] = await s.scalar(select(func.count()).select_from(changed.subquery()))
        out["records"] = None
        if records:
            out["records"] = [
                _record_dict(shadow(r))
                for r in await s.scalars(
                    changed.order_by(TwinRecord.updated_at, TwinRecord.id).limit(MAX_SHOWN_RECORDS)
                )
            ]
        return out


def to_dict(row: TwinWorld) -> dict[str, Any]:
    return {
        "id": row.id,
        "process_id": row.process_id,
        "name": row.name,
        "status": row.status,
        "refusal": row.refusal or None,
        "clock_start": row.clock_start.isoformat(),
        "clock": row.clock.isoformat(),
        "created_at": row.created_at.isoformat(),
        "finished_at": row.finished_at.isoformat() if row.finished_at else None,
    }


def _record_dict(item: objects.overlay.Shadow) -> dict[str, Any]:
    change = "deleted" if item.deleted else "created" if item.created else "updated"
    return {
        "id": item.record_id,
        "object_id": item.object_id,
        "change": change,
        "data": item.data,
        "updated_at": item.updated_at.isoformat(),
    }
