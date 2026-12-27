# SPDX-License-Identifier: LicenseRef-ABPM
"""Ciche przewidywanie (``Observer``) i raport zgodności. Nic tu nie rozstrzyga, nie opóźnia i nie zmienia zadań.

Przewidywania nie wolno pokazać przed decyzją: nie ma go w API zadań, w Budowniczym ani w raporcie, który liczy wyłącznie
zadania już zamknięte. Podpowiedź zepsułaby pomiar.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from sqlalchemy import delete, event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import world
from app.core.db import begin_write, utcnow
from app.core.errors import NotFound
from modules import audit, engine, processes
from modules.autonomy import features, history
from modules.autonomy.definition import fingerprint
from modules.autonomy.model import (
    MIN_SAMPLE,
    Case,
    Condition,
    Decided,
    Model,
    Prediction,
    needed,
    replay,
    training_window,
)
from modules.autonomy.models import DecisionPrediction, RequiredStep
from modules.autonomy.report import DEFAULT_TARGET, TARGETS, WORTH, Pair, step_stats, summary
from modules.human import HumanTask
from modules.identity import Principal

log = logging.getLogger("abpm.autonomy")

_PENDING = "autonomy.pending"
_HOOKED = "autonomy.hooked"
#: co ile sekund węzeł prowadzący nadrabia zadania bez przewidywania (np. po restarcie)
SWEEP_SECONDS = 300
MAX_SWEEP = 200


class Observer:
    """Wpięty w ``human.CREATED``. Liczy po zatwierdzeniu zadania, w tle i w osobnej sesji, więc silnik na nic nie
    czeka, a błąd zostaje w logu."""

    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        self.sessionmaker = sessionmaker
        self._background: set[asyncio.Task[None]] = set()

    def note(self, s: AsyncSession, task: HumanTask) -> None:
        if world.current() is not None or not features.measured(task):
            return
        info = s.sync_session.info
        info.setdefault(_PENDING, []).append(task.id)
        if not info.get(_HOOKED):
            info[_HOOKED] = True
            event.listen(s.sync_session, "after_commit", self._committed)
            event.listen(s.sync_session, "after_rollback", self._rolled_back)

    @staticmethod
    def _rolled_back(session: Any) -> None:
        session.info.pop(_PENDING, None)

    def _committed(self, session: Any) -> None:
        ids = session.info.pop(_PENDING, None)
        if not ids:
            return
        try:
            task = asyncio.get_running_loop().create_task(self._all(ids))
        except Exception:  # np. zamykanie pętli: zadanie zostaje, nadrobi je ``sweep``
            log.exception("Przewidywanie nie wystartowało")
            return
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    async def drain(self) -> None:
        """Czeka na pracę w tle (testy, zamknięcie aplikacji)."""
        while self._background:
            await asyncio.gather(*list(self._background), return_exceptions=True)

    async def _all(self, ids: list[str]) -> None:
        for task_id in dict.fromkeys(ids):
            try:
                await self.predict(task_id)
            except Exception:
                log.exception("Nie zapisano przewidywania dla zadania %s", task_id)

    async def predict(self, task_id: str) -> None:
        """Zapisuje przewidywanie dla otwartego zadania. Zamknięte i już policzone pomija."""
        async with self.sessionmaker() as s:
            task = await s.get(HumanTask, task_id)
            if (
                task is None
                or task.status != "open"
                or not features.measured(task)
                or await s.get(DecisionPrediction, task_id) is not None
            ):
                return
            found = await _material(s, task)
        if found is None:
            return
        process_id, print_, case, past = found
        made = (await asyncio.to_thread(Model, past)).predict(case)
        async with self.sessionmaker() as s:
            await begin_write(s)
            # ostatnie sprawdzenie w tej samej transakcji co zapis: po decyzji nie wolno już nic przewidzieć
            status = await s.scalar(
                select(HumanTask.status).where(HumanTask.id == task_id).with_for_update()
            )
            if status != "open" or await s.get(DecisionPrediction, task_id) is not None:
                await s.rollback()
                return
            s.add(
                DecisionPrediction(
                    task_id=task_id,
                    process_id=process_id,
                    step_id=task.step_id,
                    fingerprint=print_,
                    predicted=made.outcome,
                    baseline=made.baseline,
                    rule=[c.to_dict() for c in made.rule],
                    learned_from=made.learned_from,
                    made_at=utcnow(),
                )
            )
            await s.commit()

    async def sweep(self) -> int:
        async with self.sessionmaker() as s:
            ids = list(
                await s.scalars(
                    select(HumanTask.id)
                    .join(engine.ProcessRun, engine.ProcessRun.id == HumanTask.run_id)
                    .outerjoin(DecisionPrediction, DecisionPrediction.task_id == HumanTask.id)
                    .where(
                        history.measured_clause(),
                        HumanTask.status == "open",
                        engine.ProcessRun.process_id.is_not(None),
                        DecisionPrediction.task_id.is_(None),
                    )
                    .order_by(HumanTask.created_at.desc())
                    .limit(MAX_SWEEP)
                )
            )
        await self._all(ids)
        return len(ids)

    async def loop(self) -> None:
        while True:
            try:
                await self.sweep()
            except Exception:
                log.exception("Nadrabianie przewidywań zawiodło")
            await asyncio.sleep(SWEEP_SECONDS)


async def _material(
    s: AsyncSession, task: HumanTask
) -> tuple[str, str, Case, list[Decided]] | None:
    """Sprawa i historia, którą wolno było znać w chwili utworzenia zadania."""
    run = engine.ProcessRun
    row = (
        await s.execute(
            select(run.process_id, run.process_version, run.state["params"]).where(
                run.id == task.run_id, run.world_id.is_(None)
            )
        )
    ).one_or_none()
    if row is None:
        return None
    process_id, number, params = row
    if process_id is None:
        return None
    known = await history.versions(s, process_id)
    if number not in known or task.step_id not in known[number].prints:
        return None
    print_ = known[number].prints[task.step_id]
    same = {n: v for n, v in known.items() if v.prints.get(task.step_id) == print_}
    seen = await history.count(s, process_id, task.step_id, list(same), before=task.created_at)
    start, end = training_window(seen)
    past = await history.decided(s, process_id, task.step_id, same, offset=start, limit=end - start)
    case = (await history.cases(s, [(task, known[number], params)]))[task.id]
    return process_id, print_, case, past


# ---------------------------------------------------------------- raport


def _stored(row: DecisionPrediction) -> Prediction:
    rule = tuple(
        Condition(c["key"], c["label"], c["op"], c["value"], c.get("text", "")) for c in row.rule
    )
    return Prediction(row.predicted, row.baseline, rule, row.learned_from)


def _asks(step: processes.Step) -> bool:
    return step.approval if step.kind == "task" else step.kind == "review" and step.allow_reject


async def _current(
    s: AsyncSession, process: processes.Process, known: dict[int, history.Version]
) -> processes.ProcessSpec | None:
    if process.published_version is not None:
        return await processes.published_spec(s, process)
    return known[max(known)].spec if known else None


async def report(
    s: AsyncSession, actor: Principal, process_id: str, *, target: float = DEFAULT_TARGET
) -> dict[str, Any]:
    """Zgodność przewidywań z decyzjami, na bieżąco (``live``) i wstecz (``replay``). Dla osoby, która może edytować
    proces. Nie mówi nic o zadaniach, które jeszcze czekają."""
    process = await processes.get_for(s, actor, process_id, edit=True)
    known = await history.versions(s, process_id)
    spec = await _current(s, process, known)
    required = set(
        await s.scalars(select(RequiredStep.step_id).where(RequiredStep.process_id == process_id))
    )
    stored = {
        row.task_id: row
        for row in await s.scalars(
            select(DecisionPrediction).where(DecisionPrediction.process_id == process_id)
        )
    }
    loaded: list[tuple[dict[str, Any], str, list[Decided]]] = []
    for step in spec.steps if spec else []:
        print_ = fingerprint(spec, step.id) if spec else ""
        same = {n: v for n, v in known.items() if v.prints.get(step.id) == print_}
        total = await history.count(s, process_id, step.id, list(same))
        everything = await history.count(s, process_id, step.id, list(known))
        if not everything and not _asks(step):
            continue
        # wielokrotność dziesięciu, żeby model uczył się w tych samych chwilach co na bieżąco
        skip = -(-max(0, total - history.MAX_REPLAY) // 10) * 10
        head = {
            "step_id": step.id,
            "title": step.title,
            "required": step.id in required,
            #: decyzje sprzed zmiany definicji i starsze niż okno raportu
            "cut": everything - total,
            "older": skip,
        }
        loaded.append(
            (
                head,
                print_,
                await history.decided(
                    s, process_id, step.id, same, offset=skip, limit=total - skip
                ),
            )
        )

    def compute() -> dict[str, Any]:
        live: list[tuple[dict[str, Any], list[Pair]]] = []
        back: list[tuple[dict[str, Any], list[Pair]]] = []
        for head, print_, past in loaded:
            silent = [
                (d, _stored(row))
                for d in past
                if (row := stored.get(d.case.id)) is not None
                and row.fingerprint == print_
                and row.made_at < d.done
            ]
            again = replay(past)
            live.append(({**head, **step_stats(silent, target)}, silent))
            back.append(({**head, **step_stats(again, target)}, again))
        return {"live": summary(live), "replay": summary(back)}

    return {
        "process_id": process.id,
        "process_name": process.name,
        "target": target,
        "targets": list(TARGETS),
        "worth": WORTH,
        "min_sample": MIN_SAMPLE,
        "needed": needed(target),
        **await asyncio.to_thread(compute),
    }


async def set_required(
    s: AsyncSession, actor: Principal, process_id: str, step_id: str, required: bool
) -> None:
    """Oznacza krok jako obowiązkowy dla człowieka. Zmienia tylko raport, proces działa tak samo."""
    process = await processes.get_for(s, actor, process_id, edit=True)
    spec = await _current(s, process, await history.versions(s, process_id))
    if spec is None or all(step.id != step_id for step in spec.steps):
        raise NotFound("krok procesu", step_id)
    now = await s.get(RequiredStep, (process_id, step_id))
    if (now is not None) == required:
        return
    if required:
        s.add(RequiredStep(process_id=process_id, step_id=step_id))
    else:
        await s.execute(
            delete(RequiredStep).where(
                RequiredStep.process_id == process_id, RequiredStep.step_id == step_id
            )
        )
    audit.record(
        s,
        action="process.human_required",
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="process",
        target_id=process_id,
        data={"step": step_id, "required": required},
    )
