# SPDX-License-Identifier: LicenseRef-ABPM
"""Grupy otwartych zadań człowieka, które rozstrzyga ta sama decyzja, i odpowiedź zbiorcza.

``HumanTask`` (A16) zostaje źródłem prawdy: grupy liczymy na żądanie, a każde zadanie z odpowiedzi zbiorczej
przechodzi przez ``human.complete`` (uprawnienia, walidacja, audyt) i osobno budzi swój przebieg.
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Sequence
from typing import Any

from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError, Issue
from modules import audit, engine, human
from modules.human import HumanTask
from modules.identity import Permission, Principal

log = logging.getLogger("abpm.attention")

#: rodzaje zadań, które może rozstrzygnąć sama decyzja (pytania, formularze i naprawy zostają pojedyncze)
KINDS = ("approval", "review", "ack")
MIN_GROUP = 2
#: ile zadań przyjmuje jedna odpowiedź
MAX_BATCH = 100
#: ile najstarszych zadań tej osoby mających parę w tym samym kroku bierzemy do grup
MAX_SCAN = 1000

_GONE = "Tego zadania już nie ma albo nie masz do niego dostępu."
_OTHER = "To zadanie nie należy już do tej grupy. Rozstrzygnij je osobno."
_STALLED = (
    "Decyzja jest zapisana, ale proces nie ruszył dalej. Otwórz przebieg i sprawdź jego stan."
)


async def _keys(s: AsyncSession, tasks: Sequence[HumanTask]) -> dict[str, tuple[str, str]]:
    """Id zadania → (klucz grupy, nazwa procesu). Bez zadań, które muszą zostać pojedyncze."""
    run = engine.ProcessRun
    fit = [t for t in tasks if t.kind in KINDS and t.status == "open"]
    rows = await s.execute(
        select(run.id, run.process_id, run.process_version, run.name).where(
            run.id.in_({t.run_id for t in fit}), run.process_id.is_not(None)
        )
    )
    runs = {run_id: (process_id, version, name) for run_id, process_id, version, name in rows}
    split: dict[tuple[Any, ...], bool] = {}
    out: dict[str, tuple[str, str]] = {}
    for t in fit:
        if t.run_id not in runs:
            continue
        process_id, version, name = runs[t.run_id]
        if t.kind == "ack":
            step = (process_id, version, t.step_id)
            if step not in split:
                split[step] = await _is_split(s, t.run_id, t.step_id)
            if split[step]:
                continue
        if human.needs_input(t):
            continue
        shape = [process_id, version, t.step_id, t.kind, t.final, t.allow_reject, t.form]
        raw = json.dumps(shape, sort_keys=True, ensure_ascii=False)
        out[t.id] = (hashlib.sha256(raw.encode()).hexdigest()[:32], name)
    return out


async def _is_split(s: AsyncSession, run_id: str, step_id: str) -> bool:
    """Czy krok daje osobne zadanie każdej osobie (definicja z przebiegu, ta sama w całej wersji procesu)."""
    spec = await s.scalar(select(engine.ProcessRun.spec).where(engine.ProcessRun.id == run_id))
    for step in (spec or {}).get("steps") or []:
        if step.get("id") == step_id:
            return bool((step.get("assignees") or {}).get("split"))
    return True  # nieznany krok: ostrożnie, zadanie zostaje pojedyncze


async def _groups(s: AsyncSession, viewer: Principal) -> dict[str, tuple[str, list[HumanTask]]]:
    """Klucz → (nazwa procesu, zadania od najstarszego), tylko z zadań, które ta osoba może rozstrzygnąć."""
    if not viewer.can(Permission.TASK_WORK):
        return {}
    run = engine.ProcessRun
    step = (run.process_id, run.process_version, HumanTask.step_id, HumanTask.kind)
    # bez zadań z przebiegów próbnych (bliźniak)
    is_open = (
        HumanTask.status == "open",
        HumanTask.kind.in_(KINDS),
        HumanTask.world_id.is_(None),
    )
    pairs = (
        select(*step)
        .select_from(run)
        .join(HumanTask, HumanTask.run_id == run.id)
        .where(*is_open, run.process_id.is_not(None))
        .group_by(*step)
        .having(func.count() >= MIN_GROUP)
        .subquery()
    )
    stmt = (
        select(HumanTask)
        .join(run, run.id == HumanTask.run_id)
        .join(pairs, and_(*(a == b for a, b in zip(step, pairs.c, strict=True))))
        .where(*is_open)
        .order_by(HumanTask.created_at, HumanTask.id)
        .limit(MAX_SCAN)
    )
    # limit liczy się po uprawnieniach: porcjami, aż uzbiera się komplet zadań tej osoby albo skończą się sprawy,
    # inaczej starsze cudze zadania zasłaniałyby jej grupy
    tasks: list[HumanTask] = []
    after: ColumnElement[bool] | None = None
    while len(tasks) < MAX_SCAN:
        batch = list(await s.scalars(stmt if after is None else stmt.where(after)))
        if not batch:
            break
        seen = await human.visible_set(s, batch, viewer)
        # sprawy przyjęte przez kogoś innego nie wchodzą do wspólnej decyzji
        tasks += [
            t
            for t in batch
            if t.id in seen
            and human.can_decide(t, viewer)
            and human.claims.holder(t) in (None, viewer.user_id)
        ]
        if len(batch) < MAX_SCAN:
            break
        last = batch[-1]
        after = or_(
            HumanTask.created_at > last.created_at,
            and_(HumanTask.created_at == last.created_at, HumanTask.id > last.id),
        )
    tasks = tasks[:MAX_SCAN]
    keys = await _keys(s, tasks)
    out: dict[str, tuple[str, list[HumanTask]]] = {}
    for t in tasks:
        if t.id in keys:
            key, name = keys[t.id]
            out.setdefault(key, (name, []))[1].append(t)
    return {key: found for key, found in out.items() if len(found[1]) >= MIN_GROUP}


def _head(key: str, name: str, tasks: list[HumanTask]) -> dict[str, Any]:
    first = tasks[0]
    return {
        "key": key,
        "process_name": name,
        # tytuł z danymi sprawy (np. „Info {input:numer}”) nie opisuje całej grupy
        "title": first.title if all(t.title == first.title for t in tasks) else "",
        "kind": first.kind,
        "final": first.final,
        "allow_reject": first.allow_reject and first.kind != "ack",
        "count": len(tasks),
        "oldest_at": first.created_at.isoformat(),
    }


async def list_groups(s: AsyncSession, viewer: Principal) -> list[dict[str, Any]]:
    """Grupy tej osoby, największe na początku."""
    found = await _groups(s, viewer)
    heads = [_head(key, name, tasks) for key, (name, tasks) in found.items()]
    return sorted(heads, key=lambda g: (-g["count"], g["oldest_at"], g["key"]))


def _lines(text: str) -> list[str]:
    return [line.rstrip() for line in text.splitlines()]


async def get_group(
    s: AsyncSession, viewer: Principal, key: str, *, limit: int = 25, offset: int = 0
) -> dict[str, Any]:
    """Podgląd grupy: co wspólne, czym sprawy się różnią (z całej grupy) i jedna strona spraw."""
    found = (await _groups(s, viewer)).get(key)
    if found is None:
        raise DomainError(
            "attention.no_group", "Nie ma już spraw do wspólnej decyzji.", status_code=404
        )
    name, tasks = found
    first = tasks[0]
    shared = set(_lines(first.body)).intersection(*(_lines(t.body) for t in tasks[1:]))
    prefills = [t.prefill or {} for t in tasks]
    fields = [f["key"] for sec in first.form.get("sections") or [] for f in sec["fields"]]
    varying = [k for k in fields if any(p.get(k) != prefills[0].get(k) for p in prefills)]
    return {
        **_head(key, name, tasks),
        "run_id": first.run_id,
        "step_id": first.step_id,
        "form": first.form if first.kind == "review" else None,
        "varying": varying,
        "common_text": "\n".join(x for x in _lines(first.body) if x in shared).strip(),
        "common_values": {k: v for k, v in prefills[0].items() if k not in varying},
        "max_batch": MAX_BATCH,
        "total": len(tasks),
        "items": [
            {
                "id": t.id,
                "title": t.title,
                "body": t.body,
                "text": "\n".join(x for x in _lines(t.body) if x not in shared).strip(),
                "values": {k: v for k, v in (t.prefill or {}).items() if k in varying},
                "created_at": t.created_at.isoformat(),
            }
            for t in tasks[offset : offset + limit]
        ],
    }


def _check(sample: HumanTask, decision: human.Decision, text: str) -> None:
    """Błąd wspólny dla całej odpowiedzi zgłaszamy raz, zamiast przy każdej sprawie."""
    message = path = ""
    if decision == "reject":
        if sample.kind == "ack":
            message, path = "Zadania do odhaczenia można tylko potwierdzić.", "decision"
        elif sample.kind == "review" and not sample.allow_reject:
            message, path = "Tego podglądu nie można odrzucić.", "decision"
        elif not text and not sample.final:
            message, path = "Napisz powód odrzucenia.", "text"
    if message:
        issue = Issue("attention.invalid", message, path)
        raise DomainError("attention.invalid", message, issues=[issue], status_code=422)


async def answer(
    s: AsyncSession,
    actor: Principal,
    key: str,
    task_ids: Sequence[str],
    *,
    decision: human.Decision,
    text: str = "",
    listeners: Sequence[human.TaskListener] = (),
) -> dict[str, Any]:
    """Ta sama decyzja dla wskazanych zadań, każde w osobnej transakcji. Niczego spoza ``task_ids`` nie rusza."""
    ids = list(dict.fromkeys(task_ids))
    if not ids or len(ids) > MAX_BATCH:
        message = f"Zaznacz od 1 do {MAX_BATCH} spraw."
        issue = Issue("attention.batch_size", message, "task_ids")
        raise DomainError("attention.batch_size", message, issues=[issue], status_code=422)
    text = text.strip()
    done: list[str] = []
    skipped: list[dict[str, str]] = []
    stalled: list[dict[str, str]] = []

    def note(into: list[dict[str, str]], task_id: str, title: str, code: str, msg: str) -> None:
        into.append({"id": task_id, "title": title, "code": code, "message": msg})

    for task_id in ids:
        # stan z tej chwili, nie z początku pętli: w międzyczasie zadanie mógł zamknąć ktoś inny albo silnik
        task = await s.scalar(
            select(HumanTask)
            .where(HumanTask.id == task_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if task is None or task.id not in await human.visible_set(s, [task], actor):
            await s.rollback()
            note(skipped, task_id, "", "not_found", _GONE)
            continue
        title = task.title
        try:
            if task.status == "open" and human.can_decide(task, actor):
                if (await _keys(s, [task])).get(task_id, ("", ""))[0] != key:
                    raise DomainError("attention.other_group", _OTHER)
                _check(task, decision, text)
            await human.complete(s, actor, task_id, decision=decision, text=text)
            await s.commit()
        except DomainError as exc:
            await s.rollback()
            if exc.code == "attention.invalid" and not done:
                raise
            note(skipped, task_id, title, exc.code, exc.message)
            continue
        done.append(task_id)
        for listener in listeners:  # silnik wznawia proces (A15)
            try:
                await listener(task)
            except Exception:
                log.exception("Przebieg nie ruszył po odpowiedzi zbiorczej (zadanie %s)", task_id)
                note(stalled, task_id, title, "attention.stalled", _STALLED)
                break
    if done:
        audit.record(
            s,
            action="task.batch_complete",
            actor_type=audit.ActorType.USER,
            actor_id=actor.user_id,
            target_type="task_group",
            target_id=key,
            data={"decision": decision, "tasks": done, "skipped": len(skipped)},
        )
        await s.commit()
    return {"done": done, "skipped": skipped, "stalled": stalled}
