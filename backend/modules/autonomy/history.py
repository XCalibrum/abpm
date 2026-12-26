# SPDX-License-Identifier: LicenseRef-ABPM
"""Odczyt historii kroku: definicje wersji procesu, zadania jako sprawy i decyzje zbiorcze. Tylko SELECT."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from pydantic import ValidationError
from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from modules import audit, engine, immunity
from modules.autonomy import features
from modules.autonomy.definition import fingerprint
from modules.autonomy.model import Case, Decided
from modules.forms import Form
from modules.human import HumanTask
from modules.processes import ProcessSpec

#: ile najnowszych decyzji kroku przelicza raport wstecz
MAX_REPLAY = 2000
_Run = engine.ProcessRun


@dataclass(frozen=True)
class Version:
    """Opublikowana wersja procesu (niezmienna, więc wystarczy ją przeczytać raz)."""

    spec: ProcessSpec
    prints: dict[str, str]


_versions: dict[tuple[str, int], Version] = {}
_CACHE = 500


def measured_clause() -> ColumnElement[bool]:
    return (
        HumanTask.kind.in_(features.KINDS)
        & HumanTask.world_id.is_(None)
        & or_(HumanTask.kind == "approval", HumanTask.allow_reject.is_(True))
    )


async def version(s: AsyncSession, process_id: str, number: int) -> Version | None:
    """Definicja z przebiegu tej wersji. Zapis, którego XBPM już nie czyta, nie wchodzi do pomiaru."""
    key = (process_id, number)
    if key in _versions:
        return _versions[key]
    raw = await s.scalar(
        select(_Run.spec)
        .where(_Run.process_id == process_id, _Run.process_version == number)
        .limit(1)
    )
    try:
        spec = ProcessSpec.model_validate(raw)
    except ValidationError:
        return None
    found = Version(spec, {step.id: fingerprint(spec, step.id) for step in spec.steps})
    if len(_versions) >= _CACHE:
        _versions.clear()
    _versions[key] = found
    return found


async def versions(s: AsyncSession, process_id: str) -> dict[int, Version]:
    numbers = await s.scalars(
        select(_Run.process_version)
        .where(_Run.process_id == process_id, _Run.world_id.is_(None))
        .distinct()
    )
    out = {}
    for number in sorted(numbers):
        if (found := await version(s, process_id, number)) is not None:
            out[number] = found
    return out


def _closed(process_id: str, step_id: str, numbers: Sequence[int]) -> ColumnElement[bool]:
    return (
        measured_clause()
        & (HumanTask.status == "done")
        & HumanTask.completed_at.is_not(None)
        & (HumanTask.step_id == step_id)
        & (_Run.process_id == process_id)
        & _Run.process_version.in_(numbers)
        & _Run.world_id.is_(None)
    )


async def count(
    s: AsyncSession,
    process_id: str,
    step_id: str,
    numbers: Sequence[int],
    before: datetime | None = None,
) -> int:
    where = _closed(process_id, step_id, numbers)
    if before is not None:
        where &= HumanTask.completed_at < before
    stmt = select(func.count()).select_from(HumanTask).join(_Run, _Run.id == HumanTask.run_id)
    return int(await s.scalar(stmt.where(where)) or 0)


async def decided(
    s: AsyncSession,
    process_id: str,
    step_id: str,
    known: dict[int, Version],
    *,
    offset: int,
    limit: int,
) -> list[Decided]:
    """Rozstrzygnięte sprawy kroku od najdawniejszej decyzji. Kolejność ta sama co w ``model.by_time``."""
    if limit <= 0:
        return []
    rows = (
        await s.execute(
            select(HumanTask, _Run.process_version, _Run.state["params"])
            .join(_Run, _Run.id == HumanTask.run_id)
            .where(_closed(process_id, step_id, list(known)))
            .order_by(HumanTask.completed_at, HumanTask.id)
            .offset(offset)
            .limit(limit)
        )
    ).all()
    made = await cases(s, [(t, known[number], params) for t, number, params in rows])
    tasks = [t for t, _number, _params in rows]
    batches = await _batches(s, tasks)
    out = []
    for task in tasks:
        what = features.outcome(task)
        if what is not None and task.completed_at is not None:
            out.append(Decided(made[task.id], task.completed_at, what, batches.get(task.id)))
    return out


async def cases(s: AsyncSession, rows: Sequence[tuple[HumanTask, Version, Any]]) -> dict[str, Case]:
    """Sprawy w stanie z chwili utworzenia zadania: późniejsze pytania i obserwacje się nie liczą."""
    runs = {t.run_id for t, _v, _p in rows}
    steps = {t.step_id for t, _v, _p in rows}
    asked: dict[tuple[str, str], list[datetime]] = defaultdict(list)
    for run_id, step_id, at in await s.execute(
        select(HumanTask.run_id, HumanTask.step_id, HumanTask.created_at).where(
            HumanTask.run_id.in_(runs), HumanTask.step_id.in_(steps), measured_clause()
        )
    ):
        asked[(run_id, step_id)].append(at)
    finding = immunity.TaintFinding
    foreign = {
        run_id: at
        for run_id, at in await s.execute(
            select(finding.process_run_id, func.min(finding.created_at))
            .where(finding.process_run_id.in_(runs))
            .group_by(finding.process_run_id)
        )
    }
    out = {}
    for task, ver, params in rows:
        at = task.created_at
        out[task.id] = Case(
            task.id,
            at,
            features.of_task(
                task,
                Form.model_validate(task.form or {}),
                ver.spec.inputs,
                params if isinstance(params, dict) else None,
                attempt=1 + sum(1 for x in asked[(task.run_id, task.step_id)] if x < at),
                foreign=task.run_id in foreign and foreign[task.run_id] < at,
            ),
        )
    return out


async def _batches(s: AsyncSession, tasks: Sequence[HumanTask]) -> dict[str, str]:
    """Zadanie → decyzja zbiorcza (``attention``), jeśli jedna odpowiedź zamknęła co najmniej dwie sprawy."""
    if not tasks:
        return {}
    since = min(t.completed_at for t in tasks if t.completed_at is not None)
    log = audit.AuditLog
    out: dict[str, str] = {}
    for entry_id, data in await s.execute(
        select(log.id, log.data).where(log.action == "task.batch_complete", log.ts >= since)
    ):
        done = (data or {}).get("tasks")
        if isinstance(done, list) and len(done) > 1:
            out.update({str(task_id): str(entry_id) for task_id in done})
    return out
