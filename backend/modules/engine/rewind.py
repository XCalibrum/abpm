# SPDX-License-Identifier: LicenseRef-ABPM
"""Wznawianie od wybranego kroku i punkt zatrzymania (``stop_at``, status ``paused``).

Kroki wykonane od wybranego (w kolejności wykonania) zostają w historii jako unieważnione (``StepRun.voided``), a ich
wyniki i dane wypadają ze stanu przebiegu. Rekordy utworzone przez te kroki trafiają do ``state.reuse``: powtórzony
zapis aktualizuje je zamiast tworzyć duplikaty.
"""

from __future__ import annotations

import copy
from typing import TYPE_CHECKING, Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.core.errors import Conflict
from modules import audit, human
from modules.engine.models import OPEN_STATUSES, ProcessRun, StepRun
from modules.engine.parallel import failed_in
from modules.engine.proving import STATE, note_of
from modules.identity import Principal
from modules.processes import ProcessSpec, analyze_forks

#: dane stanu kluczowane krokiem, które znikają razem z unieważnionym krokiem
_STEP_STATE = (
    "rounds",
    "data",
    "tools",
    "values",
    "records",
    "matches",
    "error_rounds",
    "loops",
    "notes",
    STATE,
)
#: najwięcej zapamiętanych rekordów jednego kroku
MAX_SAVED = 2000


def reachable_steps(spec: ProcessSpec) -> set[str]:
    succ: dict[str, list[str]] = {}
    for e in spec.edges:
        succ.setdefault(e.source, []).append(e.target)
    seen: set[str] = set()
    stack = [spec.start or ""]
    while stack:
        sid = stack.pop()
        if sid in seen or spec.step(sid) is None:
            continue
        seen.add(sid)
        stack.extend(succ.get(sid, []))
    return seen


def check_stop_at(spec: ProcessSpec, stop_at: str | None) -> str | None:
    if not stop_at:
        return None
    if stop_at not in reachable_steps(spec):
        raise Conflict(
            "engine.step_missing",
            "Kroku zatrzymania nie ma w procesie albo nie da się do niego dojść.",
        )
    return stop_at


def own_steps(spec: ProcessSpec, branch_of: str | None, branch_index: int | None) -> set[str]:
    """Kroki, które wykonuje sam przebieg (bez kroków należących do jego gałęzi potomnych)."""
    forks = analyze_forks(spec)
    if branch_of is None:
        scope = {s.id for s in spec.steps}
    else:
        scope = set(forks[branch_of].branches[branch_index or 0].steps)
    for fork_id, fork in forks.items():
        if fork_id in scope:
            scope -= fork.body - {fork_id}
    return scope - {s.id for s in spec.steps if s.kind == "join" and branch_of is not None}


def remember_saved(st: dict[str, Any], step_id: str, seq: int, record_id: str) -> None:
    saved = st.setdefault("saved", {}).setdefault(step_id, [])
    if len(saved) < MAX_SAVED:
        saved.append([seq, record_id])


def next_reused(st: dict[str, Any], step_id: str) -> str | None:
    """Rekord utworzony przez ten krok przed wznowieniem (w kolejności tworzenia)."""
    queue = (st.get("reuse") or {}).get(step_id)
    return str(queue.pop(0)) if queue else None


def _drop_steps(st: dict[str, Any], dropped: set[str], since: int | None) -> None:
    st["results"] = [
        r
        for r in st.get("results", [])
        if r["step"] not in dropped and not (r["step"] == "_error" and dropped)
    ]
    for key in _STEP_STATE:
        values = st.get(key)
        if isinstance(values, dict):
            for step_id in dropped:
                values.pop(step_id, None)
    saved = st.get("saved") or {}
    reuse = st.setdefault("reuse", {})
    for step_id in dropped:
        entries = saved.get(step_id) or []
        gone = [rid for seq, rid in entries if since is None or seq >= since]
        if not gone:
            continue
        saved[step_id] = [e for e in entries if e[1] not in gone]
        reuse[step_id] = [*gone, *(reuse.get(step_id) or [])]


class Rewind:
    """Część silnika (``Engine``) odpowiedzialna za cofanie przebiegu i punkty zatrzymania."""

    if TYPE_CHECKING:  # dostarcza ``Engine``

        async def get(self, s: AsyncSession, run_id: str) -> ProcessRun: ...
        async def _finish(
            self,
            s: AsyncSession,
            run: ProcessRun,
            status: str,
            error: str | None = None,
            actor_id: str | None = None,
        ) -> None: ...
        async def _descendants(self, s: AsyncSession, ids: list[str]) -> list[ProcessRun]: ...
        def spawn(self, run_id: str) -> None: ...

    async def _records_of(self, s: AsyncSession, run_id: str) -> list[StepRun]:
        return list(
            await s.scalars(
                select(StepRun)
                .where(StepRun.run_id == run_id, StepRun.voided.is_(False))
                .order_by(StepRun.seq)
            )
        )

    async def _rewind(
        self,
        s: AsyncSession,
        run: ProcessRun,
        spec: ProcessSpec,
        st: dict[str, Any],
        from_step: str,
    ) -> None:
        """Cofa stan przebiegu (``st``) do chwili przed krokiem ``from_step`` (bez commitu)."""
        if spec.step(from_step) is None:
            raise Conflict("engine.step_missing", "Proces nie ma takiego kroku.")
        if from_step not in own_steps(spec, run.branch_of, run.branch_index):
            raise Conflict(
                "engine.step_elsewhere",
                "Ten krok należy do innej gałęzi. Wznów gałąź, która go wykonuje."
                if run.parent_run_id is None
                else "Ten krok nie należy do tej gałęzi. Wznów przebieg nadrzędny.",
            )
        records = await self._records_of(s, run.id)
        since = next((r.seq for r in reversed(records) if r.step_id == from_step), None)
        if since is None:
            return  # krok jeszcze niewykonany: nie ma czego unieważniać
        kept = [r for r in records if r.seq < since]
        void = [r for r in records if r.seq >= since]
        for rec in void:
            rec.voided = True
        dropped = {r.step_id for r in void}
        forks = analyze_forks(spec)
        for fork_id in [f for f in forks if f in dropped]:
            await self._void_branches(s, run, st, fork_id)
            dropped |= forks[fork_id].body
        history = st.setdefault("history", [])
        history.append(
            {"at": utcnow().isoformat(), "from_step": from_step, "steps": sorted(dropped)}
        )
        _drop_steps(st, dropped, since)
        # krok wykonany też wcześniej (pętla, poprawka) odzyskuje ostatni zachowany wynik
        for rec in kept:
            if rec.step_id in dropped and rec.status == "done" and rec.output:
                st["results"] = [r for r in st["results"] if r["step"] != rec.step_id]
                item = {"step": rec.step_id, "title": rec.title, "text": rec.output}
                if mark := note_of(rec.proof):
                    item["unproven"] = mark
                st["results"].append(item)

    async def _void_branches(
        self, s: AsyncSession, run: ProcessRun, st: dict[str, Any], fork_id: str
    ) -> None:
        """Gałęzie rozgałęzienia, które będzie wykonane od nowa."""
        rows = list(
            await s.scalars(
                select(ProcessRun).where(
                    ProcessRun.parent_run_id == run.id, ProcessRun.branch_of == fork_id
                )
            )
        )
        nested = await self._descendants(s, [r.id for r in rows])
        for child in [*nested, *rows]:
            state = child.state or {}
            if state.get("voided"):
                continue
            if child.status in OPEN_STATUSES:
                await self._finish(s, child, "cancelled", "Unieważnione przy wznowieniu.")
            # rekordy zapisane w gałęziach też mają być użyte ponownie
            for step_id, entries in (state.get("saved") or {}).items():
                reuse = st.setdefault("reuse", {})
                known = reuse.get(step_id) or []
                reuse[step_id] = [*known, *(rid for _, rid in entries if rid not in known)]
                (st.get("saved") or {}).pop(step_id, None)
            child.state = {**(child.state or {}), "voided": True}
            for rec in await self._records_of(s, child.id):
                rec.voided = True
        (st.get("forks") or {}).pop(fork_id, None)

    async def _reopen_parent(self, s: AsyncSession, child: ProcessRun) -> list[str]:
        """Wznowiona gałąź: przebieg nadrzędny wraca do czekania na „Połącz” (bez commitu).
        Zwraca siostry wznawiane razem z nią (anulowane przez jej błąd)."""
        parent = await s.get(ProcessRun, child.parent_run_id)
        if parent is None:
            return []
        spec = ProcessSpec.model_validate(parent.spec)
        st = copy.deepcopy(parent.state)
        fork_id = child.branch_of or ""
        info = (st.get("forks") or {}).get(fork_id)
        if info is None or child.id not in info["children"]:
            return []
        join = spec.step(info["join"])
        siblings = list(
            await s.scalars(select(ProcessRun).where(ProcessRun.id.in_(info["children"])))
        )
        others = [c for c in siblings if c.id != child.id]
        if join is not None and join.join_mode == "first":
            if any(c.status == "succeeded" for c in others):
                return []  # przebieg poszedł dalej po innej gałęzi: wznowienie tylko informacyjne
        pending = st.get("pending") or {}
        if parent.status == "waiting_time" and pending.get("phase") == "fork":
            if pending.get("record") == info["record"]:
                return []  # nadal czeka na to rozgałęzienie
        if parent.status == "running":
            raise Conflict(
                "engine.parent_running",
                "Przebieg nadrzędny właśnie pracuje. Zatrzymaj go albo poczekaj, aż skończy.",
            )
        await human.cancel_for_run(s, parent.id)
        fork_rec = await s.get(StepRun, info["record"])
        records = await self._records_of(s, parent.id)
        dropped = set(analyze_forks(spec)[fork_id].body)
        for rec in records:
            if fork_rec is not None and rec.seq > fork_rec.seq:
                rec.voided = True
                dropped.add(rec.step_id)
        _drop_steps(st, dropped, fork_rec.seq if fork_rec is not None else None)
        if fork_rec is not None:
            fork_rec.status, fork_rec.finished_at, fork_rec.voided = "waiting", None, False
        st["pending"] = {"phase": "fork", **info}
        st["error"] = None
        parent.state, parent.current_step = st, fork_id
        parent.status, parent.error, parent.finished_at, parent.wake_at = (
            "waiting_time",
            None,
            None,
            None,
        )
        restart: list[str] = []
        reason = failed_in(child.branch_name or "")
        for other in others:
            if other.status == "cancelled" and other.error == reason:
                other.status, other.error, other.finished_at = "running", None, None
                restart.append(other.id)
        if parent.parent_run_id:
            restart += await self._reopen_parent(s, parent)
        return restart

    async def continue_run(
        self, s: AsyncSession, actor: Principal, run_id: str, stop_at: str | None = None
    ) -> ProcessRun:
        """Dalej z punktu zatrzymania: przebieg i jego gałęzie w stanie ``paused``."""
        run = await self.get(s, run_id)
        stop = check_stop_at(ProcessSpec.model_validate(run.spec), stop_at)
        tree = [run, *await self._descendants(s, [run.id])]
        paused = [r for r in tree if r.status == "paused"]
        if not paused:
            raise Conflict("engine.not_paused", "Ten przebieg nie stoi w punkcie zatrzymania.")
        for row in tree:
            if row.status in OPEN_STATUSES and row.status != "running":
                st = copy.deepcopy(row.state)
                st.pop("stop_at", None)
                if stop:
                    st["stop_at"] = stop
                row.state = st
        for row in paused:
            row.status = "running"
        audit.record(
            s,
            action="process.resume",
            actor_type=audit.ActorType.USER,
            actor_id=actor.user_id,
            target_type="process",
            target_id=run.process_id or run.id,
            data={"run": run.id, "stop_at": stop, "via": "continue"},
        )
        await s.commit()
        for row in paused:
            self.spawn(row.id)
        return run
