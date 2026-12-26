# SPDX-License-Identifier: LicenseRef-ABPM
"""Globalny strumień „na żywo” (Zatoka): tylko metadane uruchomień, nigdy treść rozmów i wyników.

Szyna zdarzeń jest w pamięci węzła (``LiveHub``), a pętla uzgadniania co ``RECONCILE_S`` porównuje bazę z tym, co
już wysłano (przy pustej sali co ``IDLE_RECONCILE_S``). Dzięki temu strumień znosi dwa węzły API (klaster
deweloperski) i zgubione zdarzenia. Nasłuch nie woła modelu ani CLI: to wyłącznie zapytania do bazy, zero tokenów.
"""

from __future__ import annotations

import asyncio
import contextlib
import itertools
import logging
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Literal, Protocol

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import utcnow
from modules import agents, settings
from modules.identity import Principal, access
from modules.runtime.models import ACTIVE, AgentRun, RunEvent

log = logging.getLogger("abpm.runtime.live")

QUEUE_MAX = 1000
RECONCILE_S = 2.0
#: przy pustej sali (brak trwających przebiegów) baza jest sprawdzana rzadziej, lokalny przebieg budzi pętlę od razu
IDLE_RECONCILE_S = 30.0
SPEAK_EVERY_S = 0.4
#: po przekroczeniu najstarszy strumień użytkownika dostaje ``replaced`` (zwykle zapomniana karta
#: albo martwe połączenie), więc nowa karta zawsze się łączy i nie ma trwałej odmowy
MAX_STREAMS_PER_USER = 12
PING_S = 15.0
EVENT_WINDOW_S = 6.0
#: co ile sekund węzeł czyta z bazy znaczniki zmian elementów (tylko gdy ktoś słucha)
CHANGES_EVERY_S = 1.5
#: okno wstecz dla znaczników (transakcja mogła zatwierdzić się po czasie zapisu)
CHANGES_WINDOW_S = 10.0
LiveKind = Literal[
    "run.queued",
    "run.started",
    "run.speak",
    "run.thinking",
    "run.tool_use",
    "run.tool_result",
    "run.delegated",
    "run.finished",
]
#: rodzaje zapisanych zdarzeń przebiegu, które mają odpowiednik w strumieniu
_FROM_RUN_EVENT: dict[str, LiveKind] = {
    "tool_use": "run.tool_use",
    "tool_result": "run.tool_result",
    "thinking": "run.thinking",
}


class LiveEvent(BaseModel):
    """Stały kształt zdarzenia strumienia. Pola wyłącznie opisowe (bez promptu, wyniku, delt i ``input`` narzędzi)."""

    t: str
    kind: LiveKind
    run_id: str
    agent_id: str
    agent_name: str
    avatar: dict[str, Any] = {}
    parent_run_id: str | None = None
    conversation_id: str | None = None
    status: str | None = None
    tool: str | None = None
    ok: bool | None = None
    chars: int | None = None
    model: str | None = None
    runtime: str | None = None
    duration_ms: int | None = None
    cost_usd: float | None = None


@dataclass
class _RunMeta:
    agent_id: str
    owner_id: str
    parent_run_id: str | None
    conversation_id: str | None
    status: str = "queued"
    seen_seq: int = 0
    last_speak: float = 0.0
    pending_chars: int = 0
    #: przebieg bez wiersza w bazie (asystent tekstu): uzgadnianie z bazą go nie usuwa
    ephemeral: bool = False


_SUB_SEQ = itertools.count()


@dataclass(eq=False)
class Subscription:
    principal: Principal
    queue: asyncio.Queue[dict[str, Any] | None] = field(
        default_factory=lambda: asyncio.Queue(maxsize=QUEUE_MAX)
    )
    dropped: bool = False
    #: miejsce przejęła nowsza karta tego użytkownika (limit strumieni)
    replaced: bool = False
    seq: int = field(default_factory=lambda: next(_SUB_SEQ))


def _iso(ts: datetime) -> str:
    return ts.isoformat()


#: wirtualny agent zatoki dla asystenta tekstu (nie ma go w katalogu agentów)
ASSISTANT_ID = "assistant"


class ChangeSource(Protocol):
    """Źródło zmian elementów (A45), wpinane w ``app/cooperation.py``."""

    async def changes_since(
        self, s: AsyncSession, since: datetime
    ) -> list[tuple[str, str, datetime]]: ...

    async def allowed(
        self, s: AsyncSession, actor: Principal, kind: str, element_id: str
    ) -> bool: ...


class LiveHub:
    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        self.sessionmaker = sessionmaker
        self._subs: set[Subscription] = set()
        self._meta: dict[str, _RunMeta] = {}
        self._agents: dict[str, tuple[str, dict[str, Any]]] = {}
        self._loop_task: asyncio.Task[None] | None = None
        self._stopping: set[asyncio.Task[None]] = set()
        self._last_poll: datetime | None = None
        #: nowy przebieg na tym węźle: pętla uzgadniania wraca do szybkiego rytmu bez czekania
        self._wake = asyncio.Event()
        self.changes: ChangeSource | None = None
        self._changes_task: asyncio.Task[None] | None = None
        #: od kiedy zmiany są nowe dla tej listy odbiorców i które już wysłano
        self._changes_from: datetime = utcnow()
        self._sent: set[tuple[str, str, datetime]] = set()

    # ------------------------------------------------------------ subskrypcje

    def subscribe(self, p: Principal) -> Subscription:
        """Nowa subskrypcja. Przy limicie najstarszy strumień tego użytkownika kończy się ramką ``replaced``."""
        mine = sorted(
            (s for s in self._subs if s.principal.user_id == p.user_id), key=lambda s: s.seq
        )
        for old in mine[: max(0, len(mine) - MAX_STREAMS_PER_USER + 1)]:
            old.replaced = True
            self._subs.discard(old)
            self._push(old, None)
        sub = Subscription(p)
        if not self._subs:
            self._changes_from = utcnow()
        self._subs.add(sub)
        log.debug("Strumień na żywo +1: użytkownik %s ma %d", p.user_id, self._count(p.user_id))
        if self._loop_task is None or self._loop_task.done():
            self._loop_task = asyncio.create_task(self._reconcile_loop())
        if self.changes is not None and (self._changes_task is None or self._changes_task.done()):
            self._changes_task = asyncio.create_task(self._changes_loop())
        return sub

    def _count(self, user_id: str) -> int:
        return sum(1 for s in self._subs if s.principal.user_id == user_id)

    def unsubscribe(self, sub: Subscription) -> None:
        if sub in self._subs:
            self._subs.discard(sub)
            log.debug(
                "Strumień na żywo -1: użytkownik %s ma %d",
                sub.principal.user_id,
                self._count(sub.principal.user_id),
            )
        if not self._subs:
            self._stop_loops()

    def _stop_loops(self) -> None:
        for task in (self._loop_task, self._changes_task):
            if task is not None:
                task.cancel()
                self._stopping.add(task)
                task.add_done_callback(self._stopping.discard)
        self._loop_task = self._changes_task = None

    async def stream(self, sub: Subscription) -> AsyncIterator[dict[str, Any]]:
        """Migawka, potem zdarzenia różnicowe, ``ping`` co 15 s, ``bye`` przy zamknięciu węzła."""
        try:
            async with self.sessionmaker() as s:
                yield {"kind": "snapshot", **await self.snapshot(s, sub.principal)}
            while True:
                try:
                    item = await asyncio.wait_for(sub.queue.get(), timeout=PING_S)
                except TimeoutError:
                    yield {"kind": "ping"}
                    continue
                if item is None:
                    if sub.replaced:
                        yield {"kind": "replaced"}
                    elif not sub.dropped:
                        yield {"kind": "bye"}
                    return
                yield item
        finally:
            self.unsubscribe(sub)

    async def close(self) -> None:
        """Zamknięcie węzła: ``bye`` i koniec wszystkich strumieni (klient połączy się z nowym węzłem)."""
        for sub in list(self._subs):
            self._push(sub, None)
        self._stop_loops()
        # przerwane zapytanie musi zamknąć połączenie, zanim węzeł zamknie bazę
        await asyncio.gather(*self._stopping, return_exceptions=True)

    def _push(self, sub: Subscription, item: dict[str, Any] | None) -> None:
        try:
            sub.queue.put_nowait(item)
        except asyncio.QueueFull:
            # wolny odbiorca: zrywamy tylko jego połączenie, klient i tak zrobi reconnect z migawką
            sub.dropped = True
            self._subs.discard(sub)
            with contextlib.suppress(asyncio.QueueEmpty):
                while True:
                    sub.queue.get_nowait()
            sub.queue.put_nowait(None)

    def _broadcast(self, payload: dict[str, Any], owner_id: str) -> None:
        for sub in list(self._subs):
            if access.is_admin(sub.principal) or sub.principal.user_id == owner_id:
                self._push(sub, payload)

    # ------------------------------------------------------------ publikacja

    def track(
        self,
        run_id: str,
        *,
        agent_id: str,
        agent_name: str,
        avatar: dict[str, Any],
        owner_id: str,
        parent_run_id: str | None,
        conversation_id: str | None,
    ) -> None:
        """Rejestr przebiegu (tuż po utworzeniu) i zdarzenie ``run.queued`` (+ ``run.delegated`` dla dziecka)."""
        if run_id in self._meta:
            return
        self._agents[agent_id] = (agent_name, avatar)
        self._meta[run_id] = _RunMeta(agent_id, owner_id, parent_run_id, conversation_id)
        self._wake.set()
        self._emit(run_id, "run.queued", status="queued")
        if parent_run_id:
            self._emit(run_id, "run.delegated", status="queued")

    def track_ephemeral(self, run_id: str, owner_id: str, name: str = "Asystent tekstu") -> None:
        """Krótka praca bez przebiegu w bazie (asystent tekstu, asystent napraw): łódka na zatoce."""
        self.track(
            run_id,
            agent_id=ASSISTANT_ID,
            agent_name=name,
            avatar={"color": "amber", "variant": 0},
            owner_id=owner_id,
            parent_run_id=None,
            conversation_id=None,
        )
        meta = self._meta.get(run_id)
        if meta is not None:
            meta.ephemeral = True

    def started(self, run_id: str, model: str | None, runtime: str | None) -> None:
        meta = self._meta.get(run_id)
        if meta is None or meta.status != "queued":
            return
        meta.status = "running"
        self._emit(run_id, "run.started", status="running", model=model, runtime=runtime)

    def run_event(self, run_id: str, kind: str, seq: int, data: dict[str, Any]) -> None:
        """Zapisane zdarzenie przebiegu. Z ``data`` bierzemy wyłącznie nazwę narzędzia i znacznik błędu."""
        live_kind = _FROM_RUN_EVENT.get(kind)
        meta = self._meta.get(run_id)
        if live_kind is None or meta is None or seq <= meta.seen_seq:
            return
        meta.seen_seq = seq
        self._emit_run_event(run_id, live_kind, data)

    def speak(self, run_id: str, chars: int) -> None:
        """Delta tekstu zamieniona w impuls: najwyżej jeden na 400 ms, z liczbą znaków."""
        meta = self._meta.get(run_id)
        if meta is None or not self._subs:
            return
        meta.pending_chars += chars
        now = time.monotonic()
        if now - meta.last_speak < SPEAK_EVERY_S:
            return
        meta.last_speak = now
        n, meta.pending_chars = meta.pending_chars, 0
        self._emit(run_id, "run.speak", chars=n)

    def finished(
        self, run_id: str, status: str, duration_ms: int | None, cost_usd: float | None
    ) -> None:
        meta = self._meta.get(run_id)
        if meta is None:
            return
        self._meta.pop(run_id, None)
        self._emit_with(
            meta, run_id, "run.finished", status=status, duration_ms=duration_ms, cost_usd=cost_usd
        )

    def _emit_run_event(self, run_id: str, kind: LiveKind, data: dict[str, Any]) -> None:
        if kind == "run.tool_use":
            self._emit(run_id, kind, tool=str(data.get("name", ""))[:80])
        elif kind == "run.tool_result":
            self._emit(run_id, kind, ok=not bool(data.get("is_error")))
        else:
            self._emit(run_id, kind)

    def _emit(self, run_id: str, kind: LiveKind, **fields: Any) -> None:
        meta = self._meta.get(run_id)
        if meta is not None:
            self._emit_with(meta, run_id, kind, **fields)

    def _emit_with(self, meta: _RunMeta, run_id: str, kind: LiveKind, **fields: Any) -> None:
        if not self._subs:
            return
        try:
            name, avatar = self._agents.get(meta.agent_id, ("", {}))
            event = LiveEvent(
                t=_iso(utcnow()),
                kind=kind,
                run_id=run_id,
                agent_id=meta.agent_id,
                agent_name=name,
                avatar=avatar,
                parent_run_id=meta.parent_run_id,
                conversation_id=meta.conversation_id,
                **fields,
            )
            self._broadcast(event.model_dump(exclude_none=True), meta.owner_id)
        except Exception:
            log.warning("Zdarzenie na żywo nie zostało wysłane", exc_info=True)

    # ------------------------------------------------------------ migawka

    async def _agent_info(self, s: AsyncSession, agent_id: str) -> tuple[str, dict[str, Any]]:
        known = self._agents.get(agent_id)
        if known is not None:
            return known
        row = await s.get(agents.Agent, agent_id)
        info = (row.name, dict(row.spec.get("avatar") or {})) if row is not None else ("Agent", {})
        self._agents[agent_id] = info
        return info

    async def snapshot(self, s: AsyncSession, p: Principal) -> dict[str, Any]:
        stmt = select(AgentRun).where(AgentRun.status.in_(ACTIVE)).order_by(AgentRun.created_at)
        if not access.is_admin(p):
            stmt = stmt.where(AgentRun.owner_id == p.user_id)
        rows = list(await s.scalars(stmt))
        runs: list[dict[str, Any]] = []
        for r in rows:
            name, avatar = await self._agent_info(s, r.agent_id)
            runs.append(
                {
                    "run_id": r.id,
                    "agent_id": r.agent_id,
                    "agent_name": name,
                    "avatar": avatar,
                    "parent_run_id": r.parent_run_id,
                    "conversation_id": r.conversation_id,
                    "status": r.status,
                    "model": r.model,
                    "t": _iso(r.started_at or r.created_at),
                }
            )
        limit = max(1, int(await settings.get_value(s, settings.MAX_PARALLEL_RUNS)))
        # zajęte miejsca liczymy z bazy: to samo widać z obu węzłów klastra
        used = int(
            await s.scalar(
                select(func.count())
                .select_from(AgentRun)
                .where(AgentRun.status == "running", AgentRun.parent_run_id.is_(None))
            )
            or 0
        )
        since = utcnow() - timedelta(hours=1)
        hour = select(AgentRun).where(AgentRun.created_at >= since)
        if not access.is_admin(p):
            hour = hour.where(AgentRun.owner_id == p.user_id)
        recent = list(await s.scalars(hour))
        durations = [
            (r.finished_at - r.started_at).total_seconds() * 1000
            for r in recent
            if r.started_at and r.finished_at and r.status == "succeeded"
        ]
        return {
            "t": _iso(utcnow()),
            "runs": runs,
            "slots": {"used": min(used, limit), "limit": limit},
            "queued": sum(1 for r in rows if r.status == "queued"),
            "last_hour": {
                "runs": len(recent),
                "failed": sum(1 for r in recent if r.status in ("failed", "timeout")),
                "avg_ms": int(sum(durations) / len(durations)) if durations else None,
                "cost_usd": round(sum(r.cost_usd or 0.0 for r in recent), 4),
            },
        }

    # ------------------------------------------------------------ zmiany elementów

    async def _changes_loop(self) -> None:
        while True:
            await asyncio.sleep(CHANGES_EVERY_S)
            try:
                await self.push_changes()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.warning("Zdarzenia o zmianach nie zostały wysłane", exc_info=True)

    async def push_changes(self) -> None:
        """Zdarzenie ``element.changed`` dla osób, które widzą zmieniony element. Bez treści."""
        source = self.changes
        if source is None or not self._subs:
            return
        since = max(self._changes_from, utcnow() - timedelta(seconds=CHANGES_WINDOW_S))
        async with self.sessionmaker() as s:
            found = await source.changes_since(s, since)
            fresh = [c for c in found if c not in self._sent]
            self._sent = set(found)
            for kind, element_id, _ in fresh:
                allowed: dict[str, bool] = {}
                for sub in list(self._subs):
                    who = sub.principal.user_id
                    if who not in allowed:
                        allowed[who] = await source.allowed(s, sub.principal, kind, element_id)
                    if allowed[who]:
                        self._push(
                            sub, {"kind": "element.changed", "element": kind, "id": element_id}
                        )

    # ------------------------------------------------------------ uzgadnianie z bazą

    async def _reconcile_loop(self) -> None:
        while True:
            if self._meta:
                await asyncio.sleep(RECONCILE_S)
            else:
                # pusta sala: czekamy długo, a nowy przebieg z tego węzła przełącza na szybki rytm
                self._wake.clear()
                if self._meta:
                    continue
                try:
                    await asyncio.wait_for(self._wake.wait(), timeout=IDLE_RECONCILE_S)
                    continue
                except TimeoutError:
                    pass
            try:
                await self.reconcile()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.warning("Uzgadnianie strumienia na żywo nie powiodło się", exc_info=True)

    async def reconcile(self) -> None:
        """Jedno wspólne zapytanie dla wszystkich subskrybentów: nowe uruchomienia, zmiany statusu, nowe zdarzenia."""
        if not self._subs:
            return
        now = utcnow()
        window_start = (self._last_poll or now) - timedelta(seconds=EVENT_WINDOW_S)
        async with self.sessionmaker() as s:
            active = list(await s.scalars(select(AgentRun).where(AgentRun.status.in_(ACTIVE))))
            active_ids = {r.id for r in active}
            for r in active:
                meta = self._meta.get(r.id)
                if meta is None:
                    name, avatar = await self._agent_info(s, r.agent_id)
                    self.track(
                        r.id,
                        agent_id=r.agent_id,
                        agent_name=name,
                        avatar=avatar,
                        owner_id=r.owner_id,
                        parent_run_id=r.parent_run_id,
                        conversation_id=r.conversation_id,
                    )
                    meta = self._meta[r.id]
                    meta.status = "queued"
                if r.status == "running" and meta.status == "queued":
                    self.started(r.id, r.model, r.runtime)
            gone = [
                rid for rid, m in self._meta.items() if rid not in active_ids and not m.ephemeral
            ]
            if gone:
                for run in await s.scalars(select(AgentRun).where(AgentRun.id.in_(gone))):
                    ms = (
                        int((run.finished_at - run.started_at).total_seconds() * 1000)
                        if run.started_at and run.finished_at
                        else None
                    )
                    self.finished(run.id, run.status, ms, run.cost_usd)
                for rid in gone:  # usunięte z bazy: znikają bez zdarzenia
                    self._meta.pop(rid, None)
            if active_ids:
                events = await s.scalars(
                    select(RunEvent)
                    .where(
                        RunEvent.run_id.in_(active_ids),
                        RunEvent.ts >= window_start,
                        RunEvent.kind.in_(list(_FROM_RUN_EVENT)),
                    )
                    .order_by(RunEvent.ts, RunEvent.seq)
                )
                for e in events:
                    self.run_event(e.run_id, e.kind, e.seq, e.data)
        self._last_poll = now
