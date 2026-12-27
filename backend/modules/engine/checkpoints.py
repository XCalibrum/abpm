# SPDX-License-Identifier: LicenseRef-ABPM
"""Punkty kontrolne w przebiegu (``Checkpoint`` w definicji procesu, linia pozioma między krokami).

Przejście przez linię (``crossed``) zapisuje w stanie ``checkpoint_due`` (kolejka punktów od góry). Przebieg z tą
kolejką, zanim wykona krok pod linią, staje przed punktem. Gałęzie równoległe to osobne przebiegi, więc punkt
czeka, aż do linii dojdą wszystkie, które mogą ją jeszcze przekroczyć (gałąź pominięta warunkiem nie istnieje,
więc nie blokuje). Wtedy jeden z czekających przebiegów prowadzi punkt: rekord kroku o identyfikatorze wyliczonym
z numerów przejść (więc powstaje raz, także przy dwóch węzłach), agent z narzędziami tylko do odczytu, a gdy ma
zastrzeżenia, zadanie dla człowieka: przyjąć poprawki (wszystkie albo wybrane), iść dalej bez zmian albo odrzucić
cały proces. Poprawki zmieniają dane przebiegu (także w gałęziach), poprzednie wartości zostają w historii i w
audycie. Kroków, które zrobiły coś na zewnątrz, nikt nie powtarza.
"""

from __future__ import annotations

import asyncio
import copy
import uuid
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import world
from app.core.errors import DomainError
from app.core.redaction import redact
from modules import audit, human
from modules.engine import checkpoint_report as report
from modules.engine import excerpts, provenance
from modules.engine.models import OPEN_STATUSES, ProcessRun, StepRun
from modules.processes import Checkpoint, ProcessSpec, analyze_forks
from modules.processes import checkpoints as lines
from modules.runtime import AgentRun, Restriction

if TYPE_CHECKING:
    from modules.runtime import RunManager

DUE = "checkpoint_due"
CROSSINGS = "crossings"
#: fazy ``state.pending``: czeka na resztę gałęzi, agent sprawdza, czeka na człowieka
WAITING = "checkpoint_wait"
CHECKING = "checkpoint"
TASK = "checkpoint_task"
KIND = "checkpoint"
#: identyfikator rekordu punktu jest wyliczany, żeby dwie gałęzie nie założyły go dwa razy
_NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "xbpm:checkpoint")
MAX_HISTORY = 200

REJECTED = "Odrzucony w punkcie kontrolnym „{title}”: {reason}"
#: początek notatki punktu, po którym zmieniły się dane
ACCEPTED = "Przyjęte poprawki:"


def changed(note: str) -> bool:
    return note.startswith(ACCEPTED)


NO_AGENT = "Punkt kontrolny „{title}” nie ma agenta, który mógłby sprawdzić przebieg."
UNREADABLE = "Agent nie oddał czytelnego raportu, sprawdź przebieg samodzielnie."


def crossed(spec_data: dict[str, Any], st: dict[str, Any], source: str | None, target: str) -> None:
    """Przebieg idzie z ``source`` do ``target``: dopisuje do kolejki punkty, których linię przecina."""
    if not spec_data.get("checkpoints") or not source:
        return
    spec = ProcessSpec.model_validate(spec_data)
    due = list(st.get(DUE) or [])
    for point in lines.ordered(spec):
        if point.id not in due and (source, target) in lines.cut(spec, point):
            due.append(point.id)
            count = st.setdefault(CROSSINGS, {})
            count[point.id] = int(count.get(point.id, 0)) + 1
    if due:
        st[DUE] = due


def reachable(spec: ProcessSpec, point: Checkpoint, step_id: str | None, join: str | None) -> bool:
    """Czy przebieg stojący na ``step_id`` może jeszcze przekroczyć linię (``join``: koniec jego gałęzi)."""
    over = lines.above(spec, point)
    crossing = lines.cut(spec, point)
    seen: set[str] = set()
    stack = [step_id] if step_id in over else []
    while stack:
        current = stack.pop()
        if current is None or current in seen:
            continue
        seen.add(current)
        for edge in spec.outgoing(current, "next"):
            if (edge.source, edge.target) in crossing:
                return True
            if edge.target != join:
                stack.append(edge.target)
    return False


async def restriction_for_run(s: AsyncSession, run: AgentRun) -> Restriction | None:
    """Agent punktu kontrolnego ma tylko narzędzia odczytu i ewentualnie własny model (port A09)."""
    if run.kind != "process" or not run.conversation_id:
        return None
    rec = await s.get(StepRun, run.conversation_id)
    if rec is None or rec.kind != KIND:
        return None
    process_run = await s.get(ProcessRun, rec.run_id)
    if process_run is None:
        return Restriction()
    point = ProcessSpec.model_validate(process_run.spec).checkpoint(rec.step_id)
    return Restriction(model=point.model if point else "")


class Checkpoints:
    """Część silnika (``Engine``) odpowiedzialna za punkty kontrolne."""

    if TYPE_CHECKING:  # dostarcza ``Engine``
        sessionmaker: async_sessionmaker[AsyncSession]
        runs: RunManager
        _checkpoint_locks: dict[str, asyncio.Lock]

        async def _load(
            self, s: AsyncSession, run_id: str
        ) -> tuple[ProcessRun, ProcessSpec, dict[str, Any]]: ...
        async def _finish(
            self,
            s: AsyncSession,
            run: ProcessRun,
            status: str,
            error: str | None = None,
            actor_id: str | None = None,
        ) -> None: ...
        def spawn(self, run_id: str, *, woken: bool = False) -> None: ...
        async def _reader(self, s: AsyncSession, agent_id: str | None, scope: Any) -> Any: ...
        async def _call_agent(
            self,
            run_id: str,
            rec_id: str,
            agent_id: str,
            prompt: str,
            *,
            owner_id: str,
        ) -> tuple[Any, str]: ...
        async def _cancel_below(self, run_id: str, reason: str) -> None: ...
        async def _cancel_branch(self, run_id: str, reason: str) -> None: ...
        async def _notify_parent(self, run_id: str) -> None: ...
        async def _task_people(
            self, s: AsyncSession, point: Any, st: dict[str, Any]
        ) -> dict[str, Any]: ...

    def _checkpoint_lock(self, root_id: str) -> asyncio.Lock:
        return self._checkpoint_locks.setdefault(root_id, asyncio.Lock())

    # ---------------------------------------------------------------- rodzina przebiegów

    @staticmethod
    async def _open_family(s: AsyncSession, root_id: str) -> list[ProcessRun]:
        """Przebieg główny i jego trwające gałęzie (zakończone nie mają już trwających pod sobą)."""
        root = await s.get(ProcessRun, root_id)
        found = [root] if root is not None and root.status in OPEN_STATUSES else []
        level = [root_id]
        while level:
            rows = list(
                await s.scalars(
                    select(ProcessRun)
                    .where(
                        ProcessRun.parent_run_id.in_(level), ProcessRun.status.in_(OPEN_STATUSES)
                    )
                    .order_by(ProcessRun.created_at, ProcessRun.branch_index)
                    .execution_options(populate_existing=True)
                )
            )
            rows = [r for r in rows if not (r.state or {}).get("voided")]
            found += rows
            level = [r.id for r in rows]
        return found

    @staticmethod
    async def _whole_family(s: AsyncSession, root_id: str) -> list[ProcessRun]:
        root = await s.get(ProcessRun, root_id)
        found = [root] if root is not None else []
        level = [root_id]
        while level:
            rows = list(
                await s.scalars(
                    select(ProcessRun)
                    .where(ProcessRun.parent_run_id.in_(level))
                    .order_by(ProcessRun.created_at, ProcessRun.branch_index)
                    .execution_options(populate_existing=True)
                )
            )
            rows = [r for r in rows if not (r.state or {}).get("voided")]
            found += rows
            level = [r.id for r in rows]
        return found

    @staticmethod
    def _arrived(
        spec: ProcessSpec, point: Checkpoint, family: list[ProcessRun]
    ) -> list[ProcessRun] | None:
        """Przebiegi stojące przed punktem, albo ``None``, gdy ktoś jeszcze do niego idzie."""
        arrived: list[ProcessRun] = []
        for run in family:
            st = run.state or {}
            due = st.get(DUE) or []
            if due and due[0] == point.id:
                arrived.append(run)
                continue
            if point.id in due:
                return None
            if (st.get("pending") or {}).get("phase") == "fork":
                continue  # czeka na gałęzie, one są w rodzinie
            if reachable(spec, point, run.current_step, st.get("join")):
                return None
        return arrived

    @staticmethod
    async def _busy(s: AsyncSession, point_id: str, run_ids: list[str]) -> StepRun | None:
        """Rekord punktu, który właśnie ktoś prowadzi."""
        return await s.scalar(
            select(StepRun).where(
                StepRun.run_id.in_(run_ids),
                StepRun.step_id == point_id,
                StepRun.kind == KIND,
                StepRun.status.in_(("running", "waiting")),
                StepRun.voided.is_(False),
            )
        )

    @staticmethod
    def _park(run: ProcessRun, point_id: str) -> None:
        st = copy.deepcopy(run.state)
        st["pending"] = {"phase": WAITING, "checkpoint": point_id}
        run.state, run.status, run.wake_at = st, "waiting_time", None

    async def _poke_checkpoints(self, run_id: str) -> int:
        """Ktoś w rodzinie przestał pracować: jeśli wszyscy, na których czekał punkt, już są, budzi jednego z
        czekających, który go poprowadzi."""
        async with self.sessionmaker() as s:
            run = await s.get(ProcessRun, run_id)
            if run is None or not run.spec.get("checkpoints"):
                return 0
            root_id = (run.state or {}).get("root") or run.id
        woken: list[str] = []
        async with self._checkpoint_lock(root_id), self.sessionmaker() as s:
            family = await self._open_family(s, root_id)
            ids = [r.id for r in family]
            parked: dict[str, ProcessRun] = {}
            for r in family:
                pending = (r.state or {}).get("pending") or {}
                if r.status == "waiting_time" and pending.get("phase") == WAITING:
                    parked.setdefault(pending["checkpoint"], r)
            for point_id, waiting in parked.items():
                spec = ProcessSpec.model_validate(waiting.spec)
                point = spec.checkpoint(point_id)
                if point is not None and (
                    self._arrived(spec, point, family) is None
                    or await self._busy(s, point_id, ids) is not None
                ):
                    continue
                waiting.status = "running"
                woken.append(waiting.id)
            await s.commit()
        for found in woken:
            self.spawn(found)
        return len(woken)

    async def _wake_checkpoints(self) -> int:
        """Przebiegi stojące przed punktem, których powiadomienie przepadło (restart w złej chwili)."""
        async with self.sessionmaker() as s:
            ids = list(
                await s.scalars(
                    select(ProcessRun.id).where(
                        ProcessRun.status == "waiting_time",
                        ProcessRun.wake_at.is_(None),
                        ProcessRun.state[("pending", "phase")].as_string() == WAITING,
                    )
                )
            )
        woken = 0
        for run_id in ids:
            woken += await self._poke_checkpoints(run_id)
        return woken

    # ---------------------------------------------------------------- przed krokiem pod linią

    async def _at_checkpoint(self, run_id: str) -> bool:
        """Przebieg z niepustą kolejką punktów. ``True`` = idź dalej (punkt załatwiony)."""
        async with self.sessionmaker() as s:
            run, spec, st = await self._load(s, run_id)
            if run.status != "running" or not st.get(DUE):
                return run.status == "running"
            point = spec.checkpoint(st[DUE][0])
            pending = st.get("pending") or {}
            root_id = st.get("root") or run.id
        if point is None:  # wznowienie na definicji bez tego punktu
            return await self._drop_point(run_id)
        if pending.get("phase") == TASK and "response" in pending:
            return await self._checkpoint_decided(run_id, point, pending, root_id)
        rec_id = await self._lead(run_id, point, root_id)
        if rec_id is None:
            return False
        return await self._check(run_id, rec_id, point, root_id)

    async def _drop_point(self, run_id: str) -> bool:
        async with self.sessionmaker() as s:
            run, _spec, st = await self._load(s, run_id)
            st[DUE] = st[DUE][1:]
            if not st[DUE]:
                st.pop(DUE)
            st["pending"] = None
            run.state = st
            await s.commit()
        return True

    async def _lead(self, run_id: str, point: Checkpoint, root_id: str) -> str | None:
        """Staje przed punktem. Gdy to ostatni dochodzący, zakłada rekord punktu i go prowadzi."""
        async with self._checkpoint_lock(root_id), self.sessionmaker() as s:
            run, spec, st = await self._load(s, run_id)
            if run.status != "running" or (st.get(DUE) or [""])[0] != point.id:
                return None
            family = await self._open_family(s, root_id)
            arrived = self._arrived(spec, point, family)
            if arrived is None or await self._busy(s, point.id, [r.id for r in family]):
                self._park(run, point.id)
                await s.commit()
                return None
            key = ",".join(
                sorted(
                    f"{r.id}:{((r.state or {}).get(CROSSINGS) or {}).get(point.id, 0)}"
                    for r in arrived
                )
            )
            attempt = 0
            while True:
                rec_id = str(uuid.uuid5(_NAMESPACE, f"{root_id}:{point.id}:{key}:{attempt}"))
                if await s.get(StepRun, rec_id) is None:
                    break
                attempt += 1
            count = await s.scalar(
                select(func.count()).select_from(StepRun).where(StepRun.run_id == run.id)
            )
            s.add(
                StepRun(
                    id=rec_id,
                    run_id=run.id,
                    seq=(count or 0) + 1,
                    step_id=point.id,
                    title=point.title,
                    kind=KIND,
                )
            )
            st["pending"] = {"phase": CHECKING, "checkpoint": point.id, "record": rec_id}
            run.state = st
            try:
                await s.commit()
            except IntegrityError:  # drugi węzeł założył ten rekord w tej samej chwili
                return None
        return rec_id

    async def _context(
        self, s: AsyncSession, spec: ProcessSpec, point: Checkpoint, root_id: str
    ) -> tuple[dict[str, Any], list[str], list[str], list[str]]:
        """Dane całej rodziny (kroki nad linią), ich kolejność wykonania, droga i identyfikatory przebiegów."""
        family = await self._whole_family(s, root_id)
        over = lines.above(spec, point)
        merged: dict[str, Any] = {
            "results": [],
            "values": {},
            "data": {},
            "params": {},
            "fixes": {},
        }
        results: dict[str, dict[str, Any]] = {}
        forks = analyze_forks(spec)
        for run in family:
            st = run.state or {}
            own: set[str] | None = None
            if run.branch_of in forks:
                branches = forks[run.branch_of].branches
                index = run.branch_index or 0
                own = branches[index].steps if index < len(branches) else set()
            for entry in st.get("results") or []:
                if entry["step"] in over and (own is None or entry["step"] in own):
                    results[entry["step"]] = entry
            for key in ("values", "data"):
                for step_id, value in (st.get(key) or {}).items():
                    if step_id in over and (own is None or step_id in own):
                        merged[key][step_id] = value
            for key in ("params", "fixes"):
                merged[key].update(st.get(key) or {})
        merged["results"] = list(results.values())
        ids = [r.id for r in family]
        branch_of = {r.id: r.branch_name for r in family}
        records = await s.scalars(
            select(StepRun)
            .where(StepRun.run_id.in_(ids), StepRun.voided.is_(False))
            .order_by(StepRun.started_at, StepRun.seq)
        )
        path: list[str] = []
        order: dict[str, None] = {}
        for rec in records:
            if rec.step_id not in over and rec.kind != KIND:
                continue
            if rec.kind != KIND:
                order.setdefault(rec.step_id)
            branch = f" (gałąź {branch_of[rec.run_id]})" if branch_of.get(rec.run_id) else ""
            note = f": {rec.note.splitlines()[0][:200]}" if rec.note.strip() else ""
            path.append(f"{len(path) + 1}. {rec.title}{branch}, {rec.status}{note}")
        return merged, list(order), path, ids

    async def _check(self, run_id: str, rec_id: str, point: Checkpoint, root_id: str) -> bool:
        async with self.sessionmaker() as s:
            run, spec, _st = await self._load(s, run_id)
            pool = next((p for p in spec.pools if p.agent_id), None)
            agent_id = point.agent_id or (pool.agent_id if pool else None)
            if agent_id is None:
                return await self._checkpoint_failed(
                    run_id, rec_id, NO_AGENT.format(title=point.title)
                )
            try:
                reader = await self._reader(s, agent_id, None)
            except DomainError:
                reader = None
            merged, steps, path, _ids = await self._context(s, spec, point, root_id)
            prompt = report.prompt(
                spec,
                process=spec.name,
                title=point.title,
                instructions=point.instructions,
                input_text=run.input,
                state=merged,
                steps=steps,
                path=path,
                reader=reader,
            )
            if reader is not None:
                await excerpts.save(s, run.id, rec_id, reader.parts)
            owner_id = run.owner_id
            await s.commit()
        done, error = await self._call_agent(run_id, rec_id, agent_id, prompt, owner_id=owner_id)
        if error or done is None:
            return await self._checkpoint_failed(run_id, rec_id, error)
        return await self._checkpoint_report(run_id, rec_id, point, root_id, done.result_text or "")

    async def _checkpoint_failed(self, run_id: str, rec_id: str, message: str) -> bool:
        """Punktu nie da się przeskoczyć po cichu: przebieg staje z błędem i można go wznowić."""
        async with self.sessionmaker() as s:
            run, _spec, st = await self._load(s, run_id)
            if run.status != "running":
                return False
            rec = await s.get(StepRun, rec_id)
            if rec is not None:
                rec.status, rec.note, rec.finished_at = "failed", message, world.now()
            title = rec.title if rec is not None else ""
            st["error"] = {"step": rec.step_id if rec else "", "title": title, "message": message}
            run.state = st
            await self._finish(s, run, "failed", message)
            await s.commit()
        return False

    async def _checkpoint_report(
        self,
        run_id: str,
        rec_id: str,
        point: Checkpoint,
        root_id: str,
        answer: str,
    ) -> bool:
        parsed = report.parse(answer)
        async with self.sessionmaker() as s:
            run, spec, st = await self._load(s, run_id)
            rec = await s.get(StepRun, rec_id)
            if run.status != "running" or rec is None:
                return False
            merged, _steps, _path, ids = await self._context(s, spec, point, root_id)
            found: list[dict[str, Any]] = []
            if parsed is None:
                summary, remarks = UNREADABLE, [report.shown(answer)] if answer.strip() else []
            else:
                found, remarks = report.corrections(spec, merged, parsed, lines.above(spec, point))
                summary = report.shown(parsed.get("summary"))
            clean = parsed is not None and parsed["ok"] and not found and not remarks
            if not clean:
                effects = await _outside_effects(s, ids, lines.above(spec, point))
                try:
                    people = await self._task_people(s, point, merged)
                except DomainError as exc:
                    await s.commit()
                    return await self._checkpoint_failed(run_id, rec_id, exc.message)
                task = await human.create(
                    s,
                    owner_id=run.owner_id,
                    run_id=run.id,
                    step_id=point.id,
                    kind=KIND,
                    title=point.title,
                    body=report.body(point.title, summary, remarks, found, effects),
                    prefill={
                        "$checkpoint": {
                            "id": point.id,
                            "summary": summary,
                            "remarks": remarks,
                            "corrections": found,
                            "effects": effects,
                        }
                    },
                    assignees=people,
                    notify=point.notify,
                )
                rec.status, rec.output = "waiting", summary
                rec.note = f"Uwagi: {len(remarks)}, proponowane poprawki: {len(found)}"
                st["pending"] = {
                    "phase": TASK,
                    "checkpoint": point.id,
                    "task": task.id,
                    "record": rec.id,
                }
                run.state, run.status = st, "waiting_human"
                await s.commit()
                return False
        done = {"record": rec_id, "output": summary, "note": "W porządku"}
        return await self._release_checkpoint(run_id, point, root_id, done)

    async def _release_checkpoint(
        self, run_id: str, point: Checkpoint, root_id: str, result: dict[str, str]
    ) -> bool:
        """Punkt załatwiony: wszyscy czekający ruszają dalej. ``True`` dla przebiegu, który go prowadził.
        ``result``: czym zamknąć rekord punktu, w tej samej transakcji (inaczej ktoś mógłby go uznać za wolny)."""
        woken: list[str] = []
        async with self._checkpoint_lock(root_id), self.sessionmaker() as s:
            rec = await s.get(StepRun, result["record"])
            if rec is not None:
                rec.status, rec.finished_at = "done", world.now()
                rec.note = result["note"]
                if "output" in result:
                    rec.output = result["output"]
            for row in await self._open_family(s, root_id):
                st = copy.deepcopy(row.state)
                due = st.get(DUE) or []
                if not due or due[0] != point.id:
                    continue
                st[DUE] = due[1:]
                if not st[DUE]:
                    st.pop(DUE)
                phase = (st.get("pending") or {}).get("phase")
                if phase in (WAITING, TASK, CHECKING) or row.id == run_id:
                    st["pending"] = None
                row.state = st
                if row.id != run_id and row.status == "waiting_time" and phase == WAITING:
                    row.status = "running"
                    woken.append(row.id)
            await s.commit()
        for found in woken:
            self.spawn(found)
        return True

    # ---------------------------------------------------------------- decyzja człowieka

    async def _checkpoint_decided(
        self, run_id: str, point: Checkpoint, pending: dict[str, Any], root_id: str
    ) -> bool:
        response = pending["response"]
        async with self.sessionmaker() as s:
            run, spec, _st = await self._load(s, run_id)
            task = await human.get(s, pending["task"])
            proposed = (task.prefill.get("$checkpoint") or {}).get("corrections") or []
            actor = response.get("by")
            text = str(response.get("text") or "")
            note = ""
            if response.get("decision") == "reject":
                self._audit(s, run, point, actor, {"decision": "reject", "text": text})
                await s.commit()
            else:
                accepted = set(response.get("accept") or [])
                chosen = [c for c in proposed if c["id"] in accepted]
                await self._apply_corrections(s, spec, point, root_id, chosen, actor)
                note = "\n".join(
                    [
                        f"{ACCEPTED} {len(chosen)} z {len(proposed)}."
                        if chosen
                        else "Dalej bez zmian.",
                        *(
                            f"{c['step_title']}, {c['label']}: było {c['before']}, jest {c['after']}"
                            for c in chosen
                        ),
                        *([f"Komentarz: {text}"] if text else []),
                    ]
                )
                self._audit(
                    s,
                    run,
                    point,
                    actor,
                    {
                        "decision": "accept" if chosen else "continue",
                        "changes": [
                            {k: c[k] for k in ("step", "field", "before", "after")} for c in chosen
                        ],
                    },
                )
                await s.commit()
        if response.get("decision") == "reject":
            reason = REJECTED.format(title=point.title, reason=text)[:2000]
            await self._reject_whole(root_id, reason, actor)
            async with self.sessionmaker() as s:
                rec = await s.get(StepRun, pending["record"])
                if rec is not None:
                    rec.status, rec.note = "rejected", f"Proces odrzucony: {text}"
                    rec.finished_at = world.now()
                await s.commit()
            return False
        done = {"record": pending["record"], "note": note}
        return await self._release_checkpoint(run_id, point, root_id, done)

    @staticmethod
    def _audit(
        s: AsyncSession,
        run: ProcessRun,
        point: Checkpoint,
        actor: str | None,
        data: dict[str, Any],
    ) -> None:
        audit.record(
            s,
            action="process.checkpoint",
            actor_type=audit.ActorType.USER if actor else audit.ActorType.SYSTEM,
            actor_id=actor,
            target_type="process",
            target_id=run.process_id or run.id,
            run_id=None,
            data=redact({"run": run.id, "checkpoint": point.id, **data}),
        )

    async def _apply_corrections(
        self,
        s: AsyncSession,
        spec: ProcessSpec,
        point: Checkpoint,
        root_id: str,
        chosen: list[dict[str, Any]],
        actor: str | None,
    ) -> None:
        """Poprawki w każdym przebiegu rodziny, który ma te dane (gałęzie mają własne kopie)."""
        if not chosen:
            return
        for row in await self._whole_family(s, root_id):
            st = copy.deepcopy(row.state)
            changed = [c for c in chosen if report.apply(spec, st, c, point.title)]
            for item in changed:
                if item["step"] != report.INPUT_STEP and (step := spec.step(item["step"])):
                    provenance.confirm(st, step)
            if row.id == root_id:
                history = st.setdefault("corrections", [])
                history += [
                    {
                        "checkpoint": point.id,
                        "at": world.now().isoformat(),
                        "by": actor,
                        **{k: c[k] for k in ("step", "field", "label", "before", "after")},
                    }
                    for c in chosen
                ]
                st["corrections"] = history[-MAX_HISTORY:]
            elif not changed:
                continue
            row.state = st

    async def _reject_whole(self, root_id: str, reason: str, actor: str | None) -> None:
        """Odrzucenie całego procesu: te same skutki co anulowanie (zapisy, poczekalnia, gałęzie, podprocesy)."""
        async with self.sessionmaker() as s:
            root = await s.get(ProcessRun, root_id)
            if root is None or root.status not in OPEN_STATUSES:
                return
            pending = (root.state or {}).get("pending") or {}
            child, agent_run = pending.get("child"), pending.get("agent_run")
            await self._finish(s, root, "cancelled", reason, actor_id=actor)
            await s.commit()
        await self._cancel_below(root_id, reason)
        if child:
            await self._cancel_branch(child, reason)
        if agent_run:
            try:
                await self.runs.cancel(agent_run)
            except DomainError:
                pass  # agent zdążył skończyć
        await self._notify_parent(root_id)


async def _outside_effects(s: AsyncSession, run_ids: list[str], over: set[str]) -> list[str]:
    """Kroki nad linią, które zrobiły coś poza przebiegiem: poprawka ich nie powtórzy."""
    rows = await s.scalars(
        select(StepRun)
        .where(
            StepRun.run_id.in_(run_ids),
            StepRun.kind.in_(("service_call", "publish", "object_save")),
            StepRun.status == "done",
            StepRun.voided.is_(False),
        )
        .order_by(StepRun.started_at, StepRun.seq)
    )
    names = {
        "service_call": "Wywołanie usługi",
        "publish": "Publikacja",
        "object_save": "Zapis rekordów",
    }
    found = dict.fromkeys(f"{names[r.kind]} „{r.title}”" for r in rows if r.step_id in over)
    return list(found)


def pseudo_step(point: Checkpoint) -> Any:
    """Punkt widziany jak krok zadania człowieka (przydział osób)."""
    return SimpleNamespace(assignees=point.assignees, title=point.title)
