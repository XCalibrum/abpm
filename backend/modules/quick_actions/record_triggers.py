# SPDX-License-Identifier: LicenseRef-ABPM
"""Wyzwalacze rekordów: proces startuje sam po utworzeniu albo zmianie rekordu obiektu.

Zapis rekordu (formularz, strona, API zewnętrzne, proces, Budowniczy) woła ``note_change`` w swojej sesji. Pasujące
wyzwalacze trafiają do kolejki sesji i dopiero po zatwierdzeniu zapisu (``after_commit``) startują w tle, więc zapis
rekordu nie czeka na proces, a wycofany zapis niczego nie uruchamia. Warunek sprawdza się na rekordzie po zapisie.

Ochrona przed pętlą: przebieg z wyzwalacza ma głębokość (``RecordTriggerRun.depth``). Rekord zmieniony przez taki
przebieg (albo jego podproces) uruchamia kolejny wyzwalacz z głębokością o jeden większą, a powyżej ``MAX_DEPTH``
proces nie startuje i zostaje ślad ``loop``.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from sqlalchemy import delete, event, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import Conflict, DomainError, Issue, NotFound, ValidationFailed
from modules import audit, engine, objects
from modules.identity import Principal
from modules.quick_actions.models import RecordTrigger, RecordTriggerRun
from modules.quick_actions.service import check, object_fields, param_values, process_info
from modules.quick_actions.spec import MAX_TRIGGERS, RecordTriggerSpec

log = logging.getLogger("abpm.record_triggers")

#: najwięcej wyzwalaczy w łańcuchu (proces z wyzwalacza zmienia rekord, który uruchamia kolejny)
MAX_DEPTH = 3
#: tyle ostatnich śladów uruchomień zostaje przy wyzwalaczu
KEEP_RUNS = 100
_PENDING = "record_triggers.pending"
_HOOKED = "record_triggers.hooked"


def problems(
    obj: objects.ObjectDef, spec: RecordTriggerSpec, info: dict[str, Any] | None
) -> list[Issue]:
    """Co nie pozwala uruchomić wyzwalacza (pusta lista: gotowy). Proces musi dostać ten rekord."""
    out = check(obj, spec.params, spec.condition, info, "Warunek", "condition")
    if (
        info is not None
        and info["published"]
        and not any(p.source == "record" for p in spec.params)
    ):
        out.append(
            Issue(
                "quick_actions.trigger_needs_record",
                f"Wyzwalacz przekazuje rekord do procesu. Wybierz proces z parametrem typu „Rekord” obiektu "
                f"„{obj.name}” i ustaw go na „Ten rekord”.",
                "params",
            )
        )
    known = {f["key"] for f in object_fields(obj)}
    for n, key in enumerate(spec.fields):
        if key not in known:
            out.append(
                Issue(
                    "quick_actions.unknown_field",
                    f"Obiekt nie ma pola „{key or '?'}”.",
                    f"fields.{n}",
                )
            )
    return out


def to_spec(item: RecordTrigger) -> RecordTriggerSpec:
    return RecordTriggerSpec.model_validate(
        {
            "label": item.label,
            "description": item.description,
            "enabled": item.enabled,
            "event": item.event,
            "process_id": item.process_id,
            "params": item.params,
            "condition": item.condition or {},
            "fields": item.fields or [],
        }
    )


async def describe(
    s: AsyncSession, actor: Principal, obj: objects.ObjectDef, item: RecordTrigger
) -> dict[str, Any]:
    info = await process_info(s, actor, item.process_id)
    spec = to_spec(item)
    last = await s.scalar(
        select(RecordTriggerRun)
        .where(RecordTriggerRun.trigger_id == item.id)
        .order_by(RecordTriggerRun.created_at.desc(), RecordTriggerRun.id.desc())
        .limit(1)
    )
    return {
        "id": item.id,
        "object_id": item.object_id,
        **spec.model_dump(),
        "process_name": info["name"] if info else "",
        "problems": [i.message for i in problems(obj, spec, info)],
        "last_run": _run_dict(last) if last else None,
    }


async def list_triggers(s: AsyncSession, object_id: str) -> list[RecordTrigger]:
    rows = await s.scalars(select(RecordTrigger).where(RecordTrigger.object_id == object_id))
    return sorted(rows, key=lambda a: (a.created_at, a.id))


async def get_trigger(s: AsyncSession, object_id: str, trigger_id: str) -> RecordTrigger:
    item = await s.get(RecordTrigger, trigger_id)
    if item is None or item.object_id != object_id:
        raise NotFound("wyzwalacz rekordu", trigger_id)
    return item


def _audit(s: AsyncSession, actor: Principal, action: str, item: RecordTrigger) -> None:
    audit.record(
        s,
        action=action,
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="object",
        target_id=item.object_id,
        data={
            "record_trigger_id": item.id,
            "label": item.label,
            "process_id": item.process_id,
            "enabled": item.enabled,
        },
    )


async def save(
    s: AsyncSession,
    actor: Principal,
    obj: objects.ObjectDef,
    spec: RecordTriggerSpec,
    trigger_id: str | None = None,
) -> RecordTrigger:
    """Nowy wyzwalacz albo zmiana istniejącego. Włączony zapisuje się tylko gotowy do uruchomienia, wyłączony
    także z uwagami. Proces startuje w imieniu osoby, która ostatnio zapisała wyzwalacz."""
    objects.access.ensure_edit(actor, obj)
    item = await get_trigger(s, obj.id, trigger_id) if trigger_id else None
    others = [a for a in await list_triggers(s, obj.id) if a.id != trigger_id]
    if any(a.label.lower() == spec.label.lower() for a in others):
        raise ValidationFailed(
            "Popraw wyzwalacz rekordu.",
            [Issue("quick_actions.label_taken", "Wyzwalacz o tej nazwie już istnieje.", "label")],
        )
    if item is None and len(others) >= MAX_TRIGGERS:
        raise Conflict(
            "quick_actions.trigger_limit", f"Najwyżej {MAX_TRIGGERS} wyzwalaczy w obiekcie."
        )
    found = problems(obj, spec, await process_info(s, actor, spec.process_id))
    if found and spec.enabled:
        raise ValidationFailed("Popraw wyzwalacz rekordu.", found)
    action = "object.record_trigger_update" if item else "object.record_trigger_create"
    if item is None:
        item = RecordTrigger(object_id=obj.id)
        s.add(item)
    item.label, item.description = spec.label, spec.description
    item.enabled, item.event = spec.enabled, spec.event
    item.process_id = spec.process_id
    item.params = [p.model_dump() for p in spec.params]
    item.condition = spec.condition.model_dump()
    item.fields = list(dict.fromkeys(spec.fields))
    item.owner_id = actor.user_id
    await s.flush()
    _audit(s, actor, action, item)
    return item


async def delete_trigger(
    s: AsyncSession, actor: Principal, object_id: str, trigger_id: str
) -> None:
    objects.access.ensure_edit(actor, await objects.get(s, object_id))
    item = await get_trigger(s, object_id, trigger_id)
    _audit(s, actor, "object.record_trigger_delete", item)
    await s.delete(item)
    await s.flush()


def _run_dict(r: RecordTriggerRun) -> dict[str, Any]:
    return {
        "id": r.id,
        "record_id": r.record_id,
        "event": r.event,
        "status": r.status,
        "run_id": r.run_id,
        "error": r.error,
        "depth": r.depth,
        "created_at": r.created_at.isoformat(),
    }


async def list_runs(
    s: AsyncSession, trigger_id: str, limit: int, offset: int
) -> tuple[list[dict[str, Any]], int]:
    """Ślady uruchomień wyzwalacza, najnowsze najpierw."""
    total = await s.scalar(
        select(func.count())
        .select_from(RecordTriggerRun)
        .where(RecordTriggerRun.trigger_id == trigger_id)
    )
    rows = await s.scalars(
        select(RecordTriggerRun)
        .where(RecordTriggerRun.trigger_id == trigger_id)
        .order_by(RecordTriggerRun.created_at.desc(), RecordTriggerRun.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return [_run_dict(r) for r in rows], int(total or 0)


def _wanted(item: RecordTrigger, change: objects.records.RecordChange) -> bool:
    if item.event not in (change.kind, "both"):
        return False
    return change.kind == "create" or not item.fields or bool(change.changed & set(item.fields))


class RecordTriggers:
    """Wpięty w ``objects.records.CHANGE_HOOKS``: kolejkuje pasujące wyzwalacze w sesji zapisu, po zatwierdzeniu
    zapisu startuje procesy w tle (osobna sesja)."""

    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession], eng: engine.Engine) -> None:
        self.sessionmaker = sessionmaker
        self.engine = eng
        self._background: set[asyncio.Task[None]] = set()

    async def note_change(self, s: AsyncSession, change: objects.records.RecordChange) -> None:
        rows = await s.scalars(
            select(RecordTrigger).where(
                RecordTrigger.object_id == change.object_id, RecordTrigger.enabled.is_(True)
            )
        )
        hits = [(t.id, change) for t in rows if _wanted(t, change)]
        if not hits:
            return
        info = s.sync_session.info
        pending: list[tuple[str, objects.records.RecordChange]] = info.setdefault(_PENDING, [])
        for tid, ch in hits:
            # utworzenie i zmiana tego samego rekordu w jednym zapisie: wystarczy jedno uruchomienie
            if not any(t == tid and c.record_id == ch.record_id for t, c in pending):
                pending.append((tid, ch))
        if not info.get(_HOOKED):
            info[_HOOKED] = True
            event.listen(s.sync_session, "after_commit", self._committed)
            event.listen(s.sync_session, "after_rollback", self._rolled_back)

    @staticmethod
    def _rolled_back(session: Any) -> None:
        session.info.pop(_PENDING, None)

    def _committed(self, session: Any) -> None:
        batch = session.info.pop(_PENDING, None)
        if not batch:
            return
        task = asyncio.get_running_loop().create_task(self._run_batch(batch))
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    async def _run_batch(self, batch: list[tuple[str, objects.records.RecordChange]]) -> None:
        for trigger_id, change in batch:
            try:
                await self.fire(trigger_id, change)
            except Exception:  # pragma: no cover - ślad w logu, kolejne wyzwalacze działają dalej
                log.exception("wyzwalacz rekordu %s nie wystartował", trigger_id)

    async def drain(self) -> None:
        """Czeka na uruchomienia w tle (testy, zamknięcie aplikacji)."""
        while self._background:
            await asyncio.gather(*list(self._background), return_exceptions=True)

    async def _depth(self, s: AsyncSession, run_id: str | None) -> int:
        """Głębokość łańcucha wyzwalaczy przebiegu, który zapisał rekord (0: zapis spoza wyzwalacza)."""
        seen: set[str] = set()
        while run_id and run_id not in seen and len(seen) < 20:
            seen.add(run_id)
            depth = await s.scalar(
                select(func.max(RecordTriggerRun.depth)).where(RecordTriggerRun.run_id == run_id)
            )
            if depth:
                return int(depth)
            run = await s.get(engine.ProcessRun, run_id)
            parent = (run.state or {}).get("parent") if run else None
            run_id = parent.get("run") if isinstance(parent, dict) else None
        return 0

    async def fire(self, trigger_id: str, change: objects.records.RecordChange) -> str | None:
        """Jedno uruchomienie wyzwalacza dla zmiany rekordu. Wynik: id przebiegu albo ``None``."""
        async with self.sessionmaker() as s:
            item = await s.get(RecordTrigger, trigger_id)
            if item is None or not item.enabled:
                return None
            try:
                obj = await objects.get(s, item.object_id)
                rec = await objects.records.get_record(s, objects.live(obj), change.record_id)
            except DomainError:
                return None  # rekord usunięty albo obiekt wycofany w międzyczasie
            data = dict(rec.data or {})
            spec = to_spec(item)
            meta = {
                "id": item.id,
                "object_id": item.object_id,
                "label": item.label,
                "owner_id": item.owner_id,
            }
            if not objects.records.matches(spec.condition, data):
                return None
            depth = await self._depth(s, change.run_id) + 1
            trace = RecordTriggerRun(
                trigger_id=item.id,
                record_id=change.record_id,
                event=change.kind,
                depth=depth,
                status="",
            )
            if depth > MAX_DEPTH:
                trace.status = "loop"
                trace.error = (
                    f"Proces nie wystartował: {MAX_DEPTH} wyzwalacze rekordów uruchomiły się już po kolei "
                    "(ochrona przed pętlą)."
                )
                return await self._finish(s, meta, trace)
            actor = engine.system_actor(item.owner_id)
            info = await process_info(s, actor, item.process_id)
            found = problems(obj, spec, info)
            if found or info is None:
                trace.status, trace.error = "failed", found[0].message if found else ""
                return await self._finish(s, meta, trace)
            try:
                run = await self.engine.start(
                    s,
                    actor,
                    spec.process_id,
                    values=param_values(spec.params, info, change.record_id, data),
                    source={
                        "kind": "record_trigger",
                        "label": spec.label,
                        "origin": (await objects.records.origin(s, [rec.id])).to_dict(),
                    },
                )
            except DomainError as exc:
                await s.rollback()
                trace.status, trace.error = "failed", exc.message
                return await self._finish(s, meta, trace)
            trace.status, trace.run_id = "started", run.id
            return await self._finish(s, meta, trace)

    async def _finish(
        self, s: AsyncSession, meta: dict[str, str], trace: RecordTriggerRun
    ) -> str | None:
        s.add(trace)
        audit.record(
            s,
            action="object.record_trigger_run",
            actor_type=audit.ActorType.SYSTEM,
            actor_id=meta["owner_id"],
            run_id=trace.run_id,
            target_type="object_record",
            target_id=trace.record_id,
            outcome="success" if trace.status == "started" else "failure",
            data={
                "object_id": meta["object_id"],
                "record_trigger_id": meta["id"],
                "label": meta["label"],
                "event": trace.event,
                "status": trace.status,
                "depth": trace.depth,
                "error": trace.error,
            },
        )
        await s.flush()
        keep = (
            select(RecordTriggerRun.id)
            .where(RecordTriggerRun.trigger_id == meta["id"])
            .order_by(RecordTriggerRun.created_at.desc(), RecordTriggerRun.id.desc())
            .limit(KEEP_RUNS)
        )
        await s.execute(
            delete(RecordTriggerRun).where(
                RecordTriggerRun.trigger_id == meta["id"],
                RecordTriggerRun.id.not_in(keep.scalar_subquery()),
            )
        )
        await s.commit()
        return trace.run_id
