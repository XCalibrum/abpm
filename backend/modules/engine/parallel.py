# SPDX-License-Identifier: LicenseRef-ABPM
"""Rozgałęzienie równoległe: kroki „Rozdziel” i „Połącz”.

Każda gałąź to osobny przebieg (``ProcessRun.parent_run_id``) z kopią danych z chwili rozgałęzienia. Przebieg
nadrzędny czeka na kroku „Rozdziel” (``pending.phase == "fork"``), a gałąź dochodząca do „Połącz” kończy się
sukcesem. Gałąź z warunkiem (``Edge.when`` z danych albo ``Edge.condition`` dla AI) rusza tylko, gdy warunek jest
spełniony. Gdy nie rusza żadna, przebieg idzie od razu za „Połącz”. Kiedy iść dalej, rozstrzyga ``join_mode``: ``all`` (komplet, błąd dowolnej gałęzi kończy krok błędem)
albo ``first`` (pierwsza udana, reszta anulowana, błędy gałęzi pomijane, dopóki choć jedna może dojść).
"""

from __future__ import annotations

import asyncio
import contextlib
import copy
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from modules import objects, settings
from modules.agents import ToolScope
from modules.audit import AuditLog
from modules.engine import checkpoints, excerpts, protocol
from modules.engine.models import OPEN_STATUSES, ProcessRun, StepRun
from modules.identity import new_id
from modules.processes import ProcessSpec, Rule, Step, analyze_forks

if TYPE_CHECKING:
    from modules.runtime import RunManager

#: klucze stanu przebiegu indeksowane krokiem, które po „Połącz” przechodzą z gałęzi do przebiegu nadrzędnego
STEP_KEYS = ("data", "tools", "values", "records", "matches", "saved", "forks", "taint")
#: klucze, których gałąź nie dziedziczy po rozgałęzieniu
_OWN_KEYS = (
    "pending",
    "resume",
    "restarts",
    "repair",
    "repair_resumes",
    "history",
    "error_rounds",
    "checkpoint_due",
    "corrections",
)

WON = "Wygrała inna gałąź."
NONE_TAKEN = "Żaden warunek nie jest spełniony, gałęzie nie ruszyły."
NO_BRANCHES = "Krok „Rozdziel” nie ma poprawnych gałęzi i kroku „Połącz”."
NO_AGENT = "Brak agenta, który mógłby ocenić warunki gałęzi."
BAD_PICK = "Agent nie wskazał czytelnie, które gałęzie mają ruszyć."


def failed_in(name: str) -> str:
    return f"Błąd w gałęzi „{name}”."


def _ready(mode: str, children: list[ProcessRun]) -> bool:
    """Czy po stanach gałęzi można rozstrzygnąć, co dalej z przebiegiem nadrzędnym."""
    closed = [c for c in children if c.status not in OPEN_STATUSES]
    if mode == "first":
        return any(c.status == "succeeded" for c in closed) or len(closed) == len(children)
    return any(c.status != "succeeded" for c in closed) or len(closed) == len(children)


async def _children(s: AsyncSession, ids: list[str]) -> list[ProcessRun]:
    rows = list(await s.scalars(select(ProcessRun).where(ProcessRun.id.in_(ids))))
    return sorted(rows, key=lambda r: r.branch_index or 0)


def _join_mode(spec: ProcessSpec, join_id: str) -> str:
    join = spec.step(join_id)
    return join.join_mode if join is not None else "all"


async def branch_tree(s: AsyncSession, run_id: str) -> list[ProcessRun]:
    """Przebiegi gałęzi pod przebiegiem (także zagnieżdżone), bez unieważnionych przy wznowieniu."""
    found: list[ProcessRun] = []
    level = [run_id]
    while level:
        rows = await s.scalars(
            select(ProcessRun)
            .where(ProcessRun.parent_run_id.in_(level))
            .order_by(ProcessRun.branch_index, ProcessRun.created_at)
        )
        alive = [r for r in rows if not (r.state or {}).get("voided")]
        found += alive
        level = [r.id for r in alive]
    return found


async def rolled_back(s: AsyncSession, run_ids: list[str]) -> int:
    """Ile rekordów przywrócono po zapisach tych przebiegów."""
    total = await s.scalar(
        select(func.count(func.distinct(AuditLog.target_id))).where(
            AuditLog.action == "object_record.rollback", AuditLog.run_id.in_(run_ids)
        )
    )
    return total or 0


async def lost_race(s: AsyncSession, run: ProcessRun) -> bool:
    """Gałąź, która przegrała „pierwsza wygrywa”: jej wznowienie nie zmienia przebiegu nadrzędnego."""
    if not run.parent_run_id or run.status == "succeeded":
        return False
    parent = await s.get(ProcessRun, run.parent_run_id)
    if parent is None:
        return False
    info = ((parent.state or {}).get("forks") or {}).get(run.branch_of or "")
    if not info or _join_mode(ProcessSpec.model_validate(parent.spec), info["join"]) != "first":
        return False
    return any(c.status == "succeeded" for c in await _children(s, info["children"]))


class Parallel:
    """Część silnika (``Engine``) odpowiedzialna za rozgałęzienia."""

    if TYPE_CHECKING:  # dostarcza ``Engine``
        sessionmaker: async_sessionmaker[AsyncSession]
        runs: RunManager
        _slots: dict[str, asyncio.Semaphore]
        _checkpoint_locks: dict[str, asyncio.Lock]

        async def _load(
            self, s: AsyncSession, run_id: str
        ) -> tuple[ProcessRun, ProcessSpec, dict[str, Any]]: ...
        async def _record(self, s: AsyncSession, run: ProcessRun, step: Step) -> StepRun: ...
        async def _fail_step(
            self, run_id: str, rec_id: str | None, step: Step, message: str
        ) -> bool: ...
        async def _finish(
            self,
            s: AsyncSession,
            run: ProcessRun,
            status: str,
            error: str | None = None,
            actor_id: str | None = None,
        ) -> None: ...
        def spawn(self, run_id: str, *, woken: bool = False) -> None: ...
        async def _reader(
            self, s: AsyncSession, agent_id: str | None, scope: ToolScope | None
        ) -> protocol.Excerpts | None: ...
        def _rule_holds(
            self, spec: ProcessSpec, rule: Rule, st: dict[str, Any], seen: dict[str, str]
        ) -> bool: ...
        async def _call_agent(
            self,
            run_id: str,
            rec_id: str,
            agent_id: str,
            prompt: str,
            *,
            owner_id: str,
        ) -> tuple[Any, str]: ...
        async def _descendants(self, s: AsyncSession, ids: list[str]) -> list[ProcessRun]: ...
        async def _external_effects(self, s: AsyncSession, run_ids: list[str]) -> list[str]: ...
        async def _wake_lock_waiters(self) -> None: ...
        @staticmethod
        def _go(
            run: ProcessRun, st: dict[str, Any], target: str | None, via: str | None = None
        ) -> None: ...
        @staticmethod
        def _end_rec(
            rec: StepRun, status: str, output: str | None = None, note: str | None = None
        ) -> None: ...

    # ---------------------------------------------------------------- limit równoległości

    async def _slot(self, root_id: str | None) -> contextlib.AbstractAsyncContextManager[Any]:
        """Miejsce na agenta gałęzi: najwyżej ``processes.max_parallel_branches`` naraz w jednym przebiegu."""
        if not root_id:
            return contextlib.nullcontext()
        slot = self._slots.get(root_id)
        if slot is None:
            async with self.sessionmaker() as s:
                limit = int(await settings.get_value(s, settings.MAX_PARALLEL_BRANCHES))
            slot = self._slots.setdefault(root_id, asyncio.Semaphore(max(1, limit)))
        return slot

    # ---------------------------------------------------------------- „Rozdziel”

    async def _at_fork(self, run_id: str, step: Step) -> bool:
        async with self.sessionmaker() as s:
            run, spec, st = await self._load(s, run_id)
            if run.status != "running":
                return False
            pending = st.get("pending") or {}
            if pending.get("phase") != "fork":
                await s.commit()
                return await self._split(run_id, step)
            children = await _children(s, pending["children"])
            if not _ready(_join_mode(spec, pending["join"]), children):
                run.status, run.wake_at = "waiting_time", None
                await s.commit()
                return await self._recheck(run_id)
        return await self._join_branches(run_id, step)

    async def _split(self, run_id: str, step: Step) -> bool:
        """Sprawdza warunki gałęzi (z danych silnik, słowne jednym pytaniem do agenta) i rozdziela przebieg."""
        async with self.sessionmaker() as s:
            run, spec, st = await self._load(s, run_id)
            fork = analyze_forks(spec).get(step.id)
            rec = await self._record(s, run, step)
            rec_id = rec.id
            if fork is None or fork.join is None:
                await s.commit()
                return await self._fail_step(run_id, rec_id, step, NO_BRANCHES)
            edges = spec.outgoing(step.id, "next")
            seen: dict[str, str] = {}
            skipped = {
                i
                for i, e in enumerate(edges)
                if e.when is not None and not self._rule_holds(spec, e.when, st, seen)
            }
            worded = [i for i, e in enumerate(edges) if e.condition and e.when is None]
            pool = spec.pool(step.pool)
            agent_id = (pool.agent_id if pool else None) or next(iter(spec.agent_ids()), None)
            owner_id, process_name, results = run.owner_id, spec.name, list(st["results"])
            await s.commit()
        answer = ""
        if worded:
            if agent_id is None:
                return await self._fail_step(run_id, rec_id, step, NO_AGENT)
            async with self.sessionmaker() as s:
                reader = await self._reader(s, agent_id, None)
                prompt = protocol.fork_prompt(
                    process=process_name,
                    question=step.instructions,
                    results=results,
                    options=[edges[i].condition for i in worded],
                    reader=reader,
                )
                if reader is not None:
                    await excerpts.save(s, run_id, rec_id, reader.parts)
                await s.commit()
            done, error = await self._call_agent(
                run_id, rec_id, agent_id, prompt, owner_id=owner_id
            )
            if error or done is None:
                return await self._fail_step(run_id, rec_id, step, error)
            answer = (done.result_text or "").strip()
            picked = protocol.pick_numbers(answer, len(worded))
            if picked is None:
                return await self._fail_step(run_id, rec_id, step, BAD_PICK)
            skipped |= {i for n, i in enumerate(worded, 1) if n not in picked}
        async with self.sessionmaker() as s:
            run, spec, st = await self._load(s, run_id)
            done_rec = await s.get(StepRun, rec_id)
            if run.status != "running" or done_rec is None:
                return False
            lines = [f"{name}: {value}" for name, value in seen.items()]
            done_rec.output = "\n".join([*lines, answer] if answer else lines)
            branches = await self._open_branches(s, run, spec, st, step, done_rec, skipped)
            await s.commit()
        for child in branches:
            self.spawn(child.id)
        return await self._recheck(run_id)

    async def _open_branches(
        self,
        s: AsyncSession,
        run: ProcessRun,
        spec: ProcessSpec,
        st: dict[str, Any],
        step: Step,
        rec: StepRun,
        skipped: set[int],
    ) -> list[ProcessRun]:
        """Zakłada przebieg na każdą ruszającą gałąź i ustawia czekanie przebiegu nadrzędnego (bez commitu)."""
        fork = analyze_forks(spec)[step.id]
        join = fork.join
        assert join is not None
        root = st.get("root") or run.id
        shared = {k: v for k, v in st.items() if k not in _OWN_KEYS}
        children: list[ProcessRun] = []
        passed_over: list[str] = []
        for index, branch in enumerate(fork.branches):
            given = step.branch_names[index] if index < len(step.branch_names) else ""
            name = given.strip() or f"Gałąź {index + 1}"
            if index in skipped:
                passed_over.append(name)
                continue
            child_id = new_id()
            state = copy.deepcopy(shared)
            state.update(
                pending=None,
                error=None,
                rounds={},
                run_id=child_id,
                root=root,
                join=join,
                parent={
                    "run": run.id,
                    "step": step.id,
                    "branch": True,
                    "lineage": st.get("lineage") or [],
                },
            )
            if step.transaction and not st.get("tx"):
                state["tx"] = {
                    "scope": run.id,
                    "fork": step.id,
                    "timeout": step.lock_timeout_seconds,
                }
            # linia punktu tuż pod „Rozdziel”: gałąź przekracza ją od razu
            checkpoints.crossed(run.spec, state, step.id, branch.start)
            child = ProcessRun(
                id=child_id,
                owner_id=run.owner_id,
                process_id=run.process_id,
                process_version=run.process_version,
                name=run.name,
                spec=run.spec,
                current_step=branch.start,
                input=run.input,
                summary=run.summary,
                state=state,
                parent_run_id=run.id,
                branch_of=step.id,
                branch_index=index,
                branch_name=name,
            )
            s.add(child)
            children.append(child)
        ids = [c.id for c in children]
        rec.status = "waiting"
        notes = []
        if children:
            notes.append("Gałęzie: " + ", ".join(c.branch_name or "" for c in children))
        if passed_over:
            notes.append("Bez spełnionego warunku: " + ", ".join(passed_over))
        rec.note = "\n".join(notes)
        st["pending"] = {"phase": "fork", "children": ids, "join": join, "record": rec.id}
        st.setdefault("forks", {})[step.id] = {"children": ids, "join": join, "record": rec.id}
        run.state, run.status, run.wake_at = st, "waiting_time", None
        await s.flush()
        return children

    async def _recheck(self, run_id: str) -> bool:
        """Gałąź mogła się skończyć, zanim przebieg nadrzędny zapisał czekanie: sprawdź jeszcze raz.
        ``True`` = przebieg wrócił do pracy."""
        async with self.sessionmaker() as s:
            run = await s.get(ProcessRun, run_id)
            if run is None:
                return False
            pending = (run.state or {}).get("pending") or {}
            if pending.get("phase") != "fork" or run.status not in ("running", "waiting_time"):
                return False
            spec = ProcessSpec.model_validate(run.spec)
            if not _ready(
                _join_mode(spec, pending["join"]), await _children(s, pending["children"])
            ):
                return False
            await s.execute(
                update(ProcessRun)
                .where(ProcessRun.id == run_id, ProcessRun.status == "waiting_time")
                .values(status="running")
            )
            await s.commit()
        return True

    async def _join_branches(self, run_id: str, step: Step) -> bool:
        """Rozstrzygnięcie rozgałęzienia: anuluje niepotrzebne gałęzie, zbiera wyniki i idzie za „Połącz”."""
        async with self.sessionmaker() as s:
            run, spec, st = await self._load(s, run_id)
            pending = st.get("pending") or {}
            join_id = pending["join"]
            mode = _join_mode(spec, join_id)
            children = await _children(s, pending["children"])
            done = sorted(
                (c for c in children if c.status == "succeeded"),
                key=lambda c: (c.finished_at is None, c.finished_at, c.branch_index),
            )
            broken = [c for c in children if c.status in ("failed", "cancelled")]
            winner: ProcessRun | None = None
            failure = ""
            if mode == "first":
                if done:
                    winner = done[0]
                elif children:
                    failure = "Wszystkie gałęzie zakończyły się niepowodzeniem. " + " ".join(
                        f"{c.branch_name}: {c.error or c.status}" for c in broken
                    )
            elif broken:
                bad = broken[0]
                failure = f"Gałąź „{bad.branch_name}” zakończyła się niepowodzeniem: {bad.error or bad.status}"
            losers = [c.id for c in children if c.status in OPEN_STATUSES]
            culprit = (broken or children)[0].branch_name if children else ""
            reason = WON if winner else failed_in(culprit or "")
        for child_id in losers:
            await self._cancel_branch(child_id, reason)
        #: transakcję otworzyło to rozgałęzienie (zagnieżdżone należy do zewnętrznej)
        owns_tx = step.transaction and not st.get("tx")
        if failure:
            if owns_tx:
                failure = await self._undo_segment(run_id, step.id, pending["children"], failure)
            return await self._fail_step(run_id, pending["record"], step, failure.strip())
        async with self.sessionmaker() as s:
            run, spec, st = await self._load(s, run_id)
            if run.status != "running":
                return False
            children = await _children(s, pending["children"])
            used = [c for c in children if winner is None or c.id == winner.id]
            self._merge_branches(spec, st, step, used)
            notes = [
                f"{c.branch_name}: {'dotarła' if c.status == 'succeeded' else (c.error or c.status)}"
                for c in children
            ]
            if not children:
                notes = [NONE_TAKEN]
            if winner is not None:
                notes.insert(0, f"Pierwsza dotarła gałąź „{winner.branch_name}”.")
            join = spec.step(join_id)
            assert join is not None
            if st.get("stop_at") == join_id:  # punkt zatrzymania przed „Połącz”
                run.status, run.wake_at = "paused", None
                await s.commit()
                return False
            fork_rec = await s.get(StepRun, pending["record"])
            if fork_rec is not None:
                self._end_rec(fork_rec, "done")
            rec = await self._record(s, run, join)
            self._end_rec(rec, "done", note="\n".join(notes))
            edges = spec.outgoing(join_id, "next")
            target = edges[0].target if edges else None
            if (
                not children and target
            ):  # żadna gałąź nie ruszyła: linię w gałęziach mija sam przebieg
                checkpoints.crossed(run.spec, st, step.id, target)
            self._go(run, st, target, via=join_id)
            if owns_tx:  # zatwierdzenie: zapisy zostają, blokady znikają
                await objects.locks.release(s, run.id, step.id)
            await s.commit()
        await self._wake_lock_waiters()
        return True

    async def _undo_segment(
        self, run_id: str, fork_id: str, children: list[str], failure: str
    ) -> str:
        """Cofa zapisy odcinka przed ścieżką błędu i dopisuje do komunikatu, co cofnięto, a czego się nie da."""
        async with self.sessionmaker() as s:
            await objects.locks.rollback(s, run_id, fork_id)
            below = [r.id for r in await self._descendants(s, children)]
            # także zapisy cofnięte wcześniej, przy błędzie albo anulowaniu pojedynczej gałęzi
            total = await s.scalar(
                select(func.count(func.distinct(AuditLog.target_id))).where(
                    AuditLog.action == "object_record.rollback",
                    AuditLog.run_id.in_([*children, *below]),
                )
            )
            effects = await self._external_effects(s, [*children, *below])
            await s.commit()
        await self._wake_lock_waiters()
        parts = [failure.strip().rstrip(".") + "."]
        if total:
            parts.append(f"Cofnięto zapisy rekordów: {total}.")
        if effects:
            parts.append(f"Nie da się cofnąć: {', '.join(effects)}.")
        return " ".join(parts)

    @staticmethod
    def _merge_branches(
        spec: ProcessSpec, st: dict[str, Any], step: Step, used: list[ProcessRun]
    ) -> None:
        """Wyniki i dane kroków z gałęzi wchodzą do przebiegu nadrzędnego (w kolejności gałęzi)."""
        fork = analyze_forks(spec)[step.id]
        for child in used:
            index = child.branch_index or 0
            body = fork.branches[index].steps
            other = child.state or {}
            for item in other.get("results", []):
                if item["step"] not in body:
                    continue
                entry = {**item, "branch": child.branch_name}
                st["results"] = [r for r in st["results"] if r["step"] != item["step"]]
                st["results"].append(entry)
            for key in STEP_KEYS:
                found = {k: v for k, v in (other.get(key) or {}).items() if k in body}
                if found:
                    st.setdefault(key, {}).update(found)

    # ---------------------------------------------------------------- „Połącz” w gałęzi

    async def _at_join(self, run_id: str, step: Step) -> bool:
        async with self.sessionmaker() as s:
            run, spec, st = await self._load(s, run_id)
            if run.status != "running":
                return False
            if run.parent_run_id and st.get("join") == step.id:
                await self._finish(s, run, "succeeded")
                await s.commit()
                return False
            edges = spec.outgoing(step.id, "next")
            self._go(run, st, edges[0].target if edges else None)
            await s.commit()
        return True

    # ---------------------------------------------------------------- anulowanie i budzenie

    async def _cancel_branch(self, run_id: str, reason: str) -> None:
        """Anuluje przebieg gałęzi (albo podprocesu w gałęzi) razem z tym, co sam uruchomił."""
        async with self.sessionmaker() as s:
            run = await s.get(ProcessRun, run_id)
            if run is None or run.status not in OPEN_STATUSES:
                return
            pending = (run.state or {}).get("pending") or {}
            agent_run, child = pending.get("agent_run"), pending.get("child")
            await self._finish(s, run, "cancelled", reason)
            await s.commit()
        await self._wake_lock_waiters()
        await self._cancel_below(run_id, reason)
        if child:
            await self._cancel_branch(child, reason)
        if agent_run:
            with contextlib.suppress(DomainError):  # agent zdążył skończyć
                await self.runs.cancel(agent_run)

    async def _cancel_below(self, run_id: str, reason: str) -> None:
        """Anuluje trwające gałęzie przebiegu."""
        async with self.sessionmaker() as s:
            ids = list(
                await s.scalars(
                    select(ProcessRun.id).where(
                        ProcessRun.parent_run_id == run_id, ProcessRun.status.in_(OPEN_STATUSES)
                    )
                )
            )
        for child_id in ids:
            await self._cancel_branch(child_id, reason)

    async def _reap(self, run_id: str) -> None:
        """Przebieg zakończony (np. błędem wewnętrznym) nie może zostawić pracujących gałęzi."""
        async with self.sessionmaker() as s:
            run = await s.get(ProcessRun, run_id)
            if run is None or run.status in OPEN_STATUSES:
                return
            self._slots.pop(run_id, None)
            self._checkpoint_locks.pop(run_id, None)
        await self._cancel_below(run_id, "Przebieg nadrzędny się zakończył.")

    async def _wake_forks(self) -> int:
        """Przebiegi czekające na gałęzie, których powiadomienie przepadło (np. restart w złej chwili)."""
        async with self.sessionmaker() as s:
            waiting = list(
                await s.scalars(
                    select(ProcessRun.id).where(
                        ProcessRun.status == "waiting_time",
                        ProcessRun.wake_at.is_(None),
                        ProcessRun.state[("pending", "phase")].as_string() == "fork",
                    )
                )
            )
            ids = waiting
        woken = 0
        for run_id in ids:
            if await self._recheck(run_id):
                self.spawn(run_id, woken=True)
                woken += 1
        return woken
